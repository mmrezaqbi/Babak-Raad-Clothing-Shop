import json
import time
import uuid

from django.test import TestCase, override_settings

from orders.models import Order, OrderItem
from shop.models import Color, Product, ProductVariant, Size

from .security import sign

SECRET = "t" * 48
STOCK = "/api/fibonacci/v1/stock/"
PING = "/api/fibonacci/v1/ping/"


def item(**kw):
    return {"product_sku": "M1", "product_name": "پیراهن", "sku": "M1-BLK-M", "color": "مشکی",
            "size": "M", "stock": 10, "price": 500000, **kw}


@override_settings(FIBONACCI_API_SECRET=SECRET, FIBONACCI_API_ALLOWED_IPS=[], SECURE_SSL_REDIRECT=False, DEBUG=False)
class FibonacciApiTests(TestCase):
    def setUp(self):
        self.product = Product.objects.create(name="پیراهن", price=500000, sku="M1")
        self.variant = ProductVariant.objects.create(
            product=self.product, color=Color.objects.create(name="مشكي"),   # با حروف عربی
            size=Size.objects.create(name="M"), stock=1)

    def send(self, payload=None, *, path=STOCK, method="POST", secret=SECRET, ts=None, nonce=None,
             tamper=None, secure=True):
        body = b"" if payload is None else json.dumps(payload).encode()
        ts, nonce = str(ts or int(time.time())), nonce or uuid.uuid4().hex
        headers = {"X-Fib-Timestamp": ts, "X-Fib-Nonce": nonce,
                   "X-Fib-Signature": sign(secret, method, path, ts, nonce, body)}
        if method == "GET":
            return self.client.get(path, headers=headers, secure=secure)
        return self.client.post(path, tamper or body, content_type="application/json",
                                headers=headers, secure=secure)

    def stock_of(self):
        self.variant.refresh_from_db()
        return self.variant.stock

    def order(self, quantity, status="pending"):
        order = Order.objects.create(first_name="a", last_name="b", phone="09120000000",
                                     province="x", city="y", address="z", status=status)
        OrderItem.objects.bulk_create([OrderItem(order=order, product=self.product,
                                                 variant=self.variant, quantity=quantity)])

    def test_ping(self):
        self.assertEqual(self.send(path=PING, method="GET").status_code, 200)

    def test_updates_stock_and_adopts_sku(self):
        r = self.send({"items": [item()]})
        self.assertEqual(r.json()["updated"], 1, r.json())
        self.assertEqual(self.stock_of(), 10)
        self.assertEqual(self.variant.sku, "M1-BLK-M")

    def test_open_orders_are_reserved(self):
        self.order(3)
        self.order(2, "processing")
        self.order(4, "shipped")
        self.send({"items": [item()]})
        self.assertEqual(self.stock_of(), 5)

    def test_never_negative_and_reports_shortfall(self):
        self.order(12)
        r = self.send({"items": [item()]})
        self.assertEqual(self.stock_of(), 0)
        self.assertEqual(r.json()["shortfalls"][0]["reserved"], 12)

    def test_dry_run_changes_nothing(self):
        r = self.send({"items": [item(), item(product_sku="NEW", sku="")], "dry_run": True, "create_missing": True})
        self.assertEqual((r.json()["updated"], r.json()["created_products"]), (1, 1))
        self.assertEqual(self.stock_of(), 1)
        self.assertFalse(Product.objects.filter(sku="NEW").exists())

    def test_unknown_product_is_reported_unless_creation_requested(self):
        new = item(product_sku="NEW", sku="NEW-1", color="سفید", size="XL")
        self.assertEqual(self.send({"items": [new]}).json()["unmatched_count"], 1)
        self.send({"items": [new], "create_missing": True})
        product = Product.objects.get(sku="NEW")
        self.assertFalse(product.is_active)
        self.assertEqual(product.variants.get().stock, 10)

    def test_inactive_in_warehouse_means_zero(self):
        self.send({"items": [item(active=False)]})
        self.assertEqual(self.stock_of(), 0)

    def test_security(self):
        data = {"items": [item()]}
        self.assertEqual(self.send(data, secret="w" * 48).status_code, 401)
        self.assertEqual(self.send(data, ts=int(time.time()) - 3600).status_code, 401)
        self.assertEqual(self.send(data, tamper=json.dumps({"items": [item(stock=999)]}).encode()).status_code, 401)
        self.assertEqual(self.send(data, secure=False).status_code, 403)
        self.assertEqual(self.client.post(STOCK, "{}", content_type="application/json", secure=True).status_code, 401)
        self.assertEqual(self.stock_of(), 1)
        nonce = uuid.uuid4().hex
        self.assertEqual(self.send(data, nonce=nonce).status_code, 200)
        self.assertEqual(self.send(data, nonce=nonce).status_code, 409)

    def test_invalid_rows_change_nothing(self):
        for bad in (-1, 1.5, True, "3", 10 ** 9):
            r = self.send({"items": [item(), item(size="L", stock=bad)]})
            self.assertEqual(r.status_code, 400, bad)
        self.assertEqual(self.stock_of(), 1)

    @override_settings(FIBONACCI_API_SECRET="short")
    def test_disabled_without_strong_secret(self):
        self.assertEqual(self.send(path=PING, method="GET", secret="short").status_code, 404)

    @override_settings(FIBONACCI_API_ALLOWED_IPS=["10.0.0.1"])
    def test_ip_allowlist(self):
        self.assertEqual(self.send(path=PING, method="GET").status_code, 403)
