from datetime import date
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import translation

from cart.models import Cart
from orders import reports
from orders.attribution import resolve
from orders.models import Order, TrafficSource
from shop.models import Color, Product, ProductPrice, Size

BROWSER = {"Accept": "text/html,application/xhtml+xml", "User-Agent": "Mozilla/5.0 (Windows NT 10.0)"}

CUSTOMER = {
    "first_name": "علی", "last_name": "رضایی", "phone": "09120000000", "email": "",
    "country": "IR", "province": "تهران", "city": "تهران", "address": "خیابان آزادی",
    "address_line2": "", "postal_code": "", "note": "", "payment_method": "cash_on_delivery",
}


class ResolveTests(TestCase):
    """The seeded rules recognise the common platforms."""

    def key(self, *args, **kw):
        return resolve(*args, **kw)[0]

    def test_utm_sources(self):
        self.assertEqual(self.key("instagram", "", ""), "instagram")
        self.assertEqual(self.key("IG", "", ""), "instagram")
        self.assertEqual(self.key("torob", "", ""), "torob")
        self.assertEqual(self.key("emalls", "", ""), "emalls")
        self.assertEqual(self.key("telegram", "", ""), "telegram")

    def test_referrer_hosts(self):
        self.assertEqual(self.key("", "l.instagram.com", ""), "instagram")
        self.assertEqual(self.key("", "www.google.com", ""), "google")
        self.assertEqual(self.key("", "www.google.com.tr", ""), "google")
        self.assertEqual(self.key("", "torob.com", ""), "torob")
        self.assertEqual(self.key("", "t.me", ""), "telegram")
        self.assertNotEqual(self.key("", "notgoogle.com", ""), "google")

    def test_utm_beats_referrer_and_referrer_beats_click_id(self):
        self.assertEqual(self.key("torob", "www.google.com", ""), "torob")
        self.assertEqual(self.key("", "l.instagram.com", "fbclid"), "instagram")
        self.assertEqual(self.key("", "", "fbclid"), "facebook")

    def test_paid_and_unknown(self):
        key, channel, _ = resolve("", "", "gclid")
        self.assertEqual((key, channel), ("google", "paid"))
        key, channel, _ = resolve("instagram", "", "", "cpc")
        self.assertEqual((key, channel), ("instagram", "paid"))
        key, channel, raw = resolve("", "blog.example.org", "")
        self.assertEqual((key, channel, raw), ("other", "referral", "blog.example.org"))
        self.assertEqual(resolve("newsletter", "", "", "email")[1], "email")


class AttributionFlowTests(TestCase):
    def setUp(self):
        self.p = Product.objects.create(name="شال", price=Decimal("1000"), discount_percent=20)

    def visit(self, url="/", **headers):
        return self.client.get(url, headers={**BROWSER, **headers})

    def session(self):
        return self.client.session

    def test_first_touch_is_kept_and_last_touch_updates(self):
        self.visit("/cart/", Referer="https://www.google.com/")
        self.visit("/cart/?utm_source=instagram&utm_medium=social&utm_campaign=winter")
        self.visit("/cart/")  # direct visit must not overwrite last touch
        s = self.session()
        self.assertEqual(s["attr_first"]["source"], "google")
        self.assertEqual(s["attr_last"]["source"], "instagram")
        self.assertEqual(s["attr_last"]["campaign"], "winter")

    def test_internal_referrer_and_bots_and_ajax_are_ignored(self):
        self.visit("/cart/", Referer="http://testserver/cart/")
        self.assertEqual(self.session()["attr_first"]["source"], "direct")
        bot = self.client_class()
        bot.get("/cart/?utm_source=torob", headers={"Accept": "text/html", "User-Agent": "Googlebot/2.1"})
        self.assertNotIn("attr_first", bot.session)
        ajax = self.client_class()
        ajax.get("/cart/?utm_source=torob", headers={**BROWSER, "X-Requested-With": "XMLHttpRequest"})
        self.assertNotIn("attr_first", ajax.session)

    def place_order(self, quantity=2):
        self.client.post(reverse("cart:add", args=[self.p.pk]), {"quantity": quantity})
        return self.client.post(reverse("orders:checkout"), CUSTOMER)

    def test_order_stores_first_and_last_touch(self):
        self.visit("/cart/?utm_source=torob&utm_medium=referral")
        self.visit("/cart/", Referer="https://l.instagram.com/")
        resp = self.place_order()
        order = Order.objects.get()
        self.assertRedirects(resp, reverse("orders:confirmation", args=[order.token]))
        self.assertEqual(order.first_source.key, "torob")
        self.assertEqual(order.first_channel, "price_comparison")
        self.assertEqual(order.source.key, "instagram")
        self.assertEqual(order.channel, "social")
        self.assertEqual(order.referrer_host, "l.instagram.com")

    def test_direct_order_and_gclid_paid(self):
        self.place_order()
        o = Order.objects.get()
        self.assertEqual((o.source.key, o.channel), ("direct", "direct"))
        o.delete()
        c = self.client_class()
        c.get("/cart/?gclid=abc123&utm_campaign=sale", headers=BROWSER)
        c.post(reverse("cart:add", args=[self.p.pk]), {"quantity": 1})
        c.post(reverse("orders:checkout"), CUSTOMER)
        o = Order.objects.get()
        self.assertEqual((o.source.key, o.channel, o.click_id_type, o.click_id, o.campaign),
                         ("google", "paid", "gclid", "abc123", "sale"))

    def test_order_snapshots_prices_and_empties_cart(self):
        self.place_order(quantity=2)
        order = Order.objects.get()
        self.assertEqual((order.subtotal, order.discount_total, order.total),
                         (Decimal("2000"), Decimal("400"), Decimal("1600")))
        item = order.items.get()
        self.assertEqual((item.product_name, item.unit_price, item.quantity), ("شال", Decimal("800"), 2))
        self.assertTrue(Cart.objects.get().is_empty)
        # later catalog edits must not rewrite history
        self.p.price = Decimal("5000"); self.p.name = "عوض شد"; self.p.save()
        item.refresh_from_db(); order.refresh_from_db()
        self.assertEqual((item.product_name, item.unit_price, order.total), ("شال", Decimal("800"), Decimal("1600")))

    def test_variant_names_are_snapshotted(self):
        size, color = Size.objects.create(name="M"), Color.objects.create(name="سبز")
        p = Product.objects.create(name="ست", price=Decimal("100")); p.sizes.add(size); p.colors.add(color)
        self.client.post(reverse("cart:add", args=[p.pk]), {"size": size.pk, "color": color.pk})
        self.client.post(reverse("orders:checkout"), CUSTOMER)
        item = Order.objects.get().items.get()
        self.assertEqual((item.size_name, item.color_name), ("M", "سبز"))

    def test_empty_cart_cannot_checkout_and_invalid_form_creates_nothing(self):
        self.assertRedirects(self.client.get(reverse("orders:checkout")), reverse("cart:detail"))
        self.client.post(reverse("cart:add", args=[self.p.pk]), {"quantity": 1})
        bad = {**CUSTOMER, "phone": "abc"}
        self.assertEqual(self.client.post(reverse("orders:checkout"), bad).status_code, 200)
        self.assertEqual(Order.objects.count(), 0)
        self.assertFalse(Cart.objects.get().is_empty)

    def test_confirmation_requires_the_token(self):
        self.place_order()
        order = Order.objects.get()
        self.assertEqual(self.client_class().get(reverse("orders:confirmation", args=[order.token])).status_code, 200)
        self.assertEqual(self.client.get(reverse("orders:confirmation", args=["wrong"])).status_code, 404)
        self.assertEqual(self.client.get(f"/fa/orders/{order.number}/confirmation/").status_code, 404)

    def test_logged_in_order_is_linked_to_user(self):
        u = get_user_model().objects.create_user("ali", password="pw12345!")
        self.client.login(username="ali", password="pw12345!")
        self.place_order()
        self.assertEqual(Order.objects.get().user, u)


class ReportTests(TestCase):
    def make(self, source, total, first=None, status="pending", paid=True, campaign=""):
        s = TrafficSource.objects.get(key=source)
        f = TrafficSource.objects.get(key=first or source)
        return Order.objects.create(
            first_name="a", last_name="b", phone="0912000000", province="p", city="c", address="x",
            total=Decimal(total), source=s, first_source=f, status=status, campaign=campaign,
            payment_status="paid" if paid else "unpaid")

    def test_sales_by_source_and_channel(self):
        self.make("instagram", 100); self.make("instagram", 300); self.make("torob", 50)
        self.make("google", 999, status="cancelled")          # excluded
        self.make("google", 999, paid=False)                  # unpaid excluded by default
        rows = {r["source__key"]: r for r in reports.sales_by_source()}
        self.assertEqual(set(rows), {"instagram", "torob"})
        self.assertEqual((rows["instagram"]["orders"], rows["instagram"]["revenue"], rows["instagram"]["avg_order_value"]),
                         (2, Decimal("400"), Decimal("200")))
        self.assertEqual(len(reports.sales_by_source(only_paid=False)), 3)
        channels = {r["channel"]: r["revenue"] for r in reports.sales_by_channel()}
        self.assertEqual(channels, {"social": Decimal("400"), "price_comparison": Decimal("50")})

    def test_first_touch_attribution_and_campaigns(self):
        self.make("instagram", 100, first="torob", campaign="winter")
        self.assertEqual(reports.sales_by_source(attribution="first")[0]["first_source__key"], "torob")
        self.assertEqual(reports.sales_by_source(attribution="last")[0]["source__key"], "instagram")
        self.assertEqual(reports.sales_by_campaign()[0]["campaign"], "winter")
        self.assertEqual(reports.sales_by_source(start=date(2000, 1, 1), end=date(2000, 1, 2)), [])

    def test_manual_order_totals_and_channel(self):
        s = TrafficSource.objects.get(key="phone")
        o = Order.objects.create(first_name="a", last_name="b", phone="0912000000", province="p", city="c",
                                 address="x", source=s, created_via="admin", shipping_cost=Decimal("10"))
        self.assertEqual(o.channel, "offline")
        p = Product.objects.create(name="کت", price=Decimal("200"), special_price=Decimal("150"))
        o.items.create(product=p, quantity=2)
        o.recalculate_totals()
        self.assertEqual((o.subtotal, o.discount_total, o.total), (Decimal("400"), Decimal("100"), Decimal("310")))


class AdminManualOrderTests(TestCase):
    def test_staff_can_create_a_manual_order_with_a_source(self):
        get_user_model().objects.create_superuser("admin", "a@a.com", "pw")
        self.client.login(username="admin", password="pw")
        p = Product.objects.create(name="شال", price=Decimal("100"))
        src = TrafficSource.objects.get(key="instagram_dm")
        data = {
            "first_name": "x", "last_name": "y", "phone": "09120000001", "country": "IR", "province": "p",
            "city": "c", "address": "z", "status": "pending", "payment_status": "unpaid",
            "payment_method": "cash_on_delivery", "shipping_cost": "0", "source": src.pk, "currency": "IRT",
            "items-TOTAL_FORMS": "1", "items-INITIAL_FORMS": "0", "items-MIN_NUM_FORMS": "0",
            "items-MAX_NUM_FORMS": "1000", "items-0-product": p.pk, "items-0-quantity": "3",
        }
        resp = self.client.post("/admin/orders/order/add/", data)
        self.assertEqual(resp.status_code, 302)
        o = Order.objects.get()
        self.assertEqual((o.created_via, o.source.key, o.channel, o.total), ("admin", "instagram_dm", "offline", Decimal("300")))
        self.assertEqual(o.items.get().product_name, "شال")
        # website orders are locked, manual ones stay editable
        self.assertEqual(self.client.get(f"/admin/orders/order/{o.pk}/change/").status_code, 200)


class StockOrderTests(TestCase):
    def setUp(self):
        from shop.models import ProductVariant
        self.s, self.m = Size.objects.create(name="S"), Size.objects.create(name="M")
        self.black = Color.objects.create(name="مشکی")
        self.p = Product.objects.create(name="مانتو", price=Decimal("1000"))
        self.v_s = ProductVariant.objects.create(product=self.p, color=self.black, size=self.s, stock=5)
        self.v_m = ProductVariant.objects.create(product=self.p, color=self.black, size=self.m, stock=2)

    def add(self, size, qty):
        return self.client.post(reverse("cart:add", args=[self.p.pk]),
                                {"size": size.pk, "color": self.black.pk, "quantity": qty})

    def checkout(self):
        return self.client.post(reverse("orders:checkout"), CUSTOMER)

    def stock(self, v):
        v.refresh_from_db()
        return v.stock

    def test_order_reserves_only_the_purchased_variant(self):
        self.add(self.s, 3)
        self.checkout()
        order = Order.objects.get()
        self.assertEqual((self.stock(self.v_s), self.stock(self.v_m)), (2, 2))
        item = order.items.get()
        self.assertEqual((item.variant, item.size_name, item.color_name, item.quantity), (self.v_s, "S", "مشکی", 3))

    def test_two_variants_in_one_order(self):
        self.add(self.s, 1); self.add(self.m, 2)
        self.checkout()
        self.assertEqual((self.stock(self.v_s), self.stock(self.v_m)), (4, 0))

    def test_stock_that_vanished_before_checkout_blocks_the_whole_order(self):
        self.add(self.s, 1); self.add(self.m, 2)
        from shop.models import ProductVariant
        ProductVariant.objects.filter(pk=self.v_m.pk).update(stock=1)   # someone else bought one
        resp = self.checkout()
        self.assertRedirects(resp, reverse("cart:detail"))
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual((self.stock(self.v_s), self.stock(self.v_m)), (5, 1))  # nothing was reserved
        from cart.models import Cart
        self.assertEqual(Cart.objects.get().items.count(), 2)                   # cart kept

    def test_cancelling_returns_stock_once(self):
        self.add(self.s, 3); self.checkout()
        order = Order.objects.get()
        order.status = Order.Status.CANCELLED; order.save()
        self.assertEqual(self.stock(self.v_s), 5)
        order.refresh_from_db(); order.save(); order.recalculate_totals()   # must not restock again
        self.assertEqual(self.stock(self.v_s), 5)
        self.assertTrue(order.stock_restored)

    def test_cancelling_paid_order_does_not_restore_stock_before_refund(self):
        from shop.models import ProductVariant
        ProductVariant.objects.filter(pk=self.v_s.pk).update(stock=2)
        order = Order.objects.create(
            first_name="a", last_name="b", phone="09120000000",
            province="p", city="c", address="x",
        )
        order.items.create(variant=self.v_s, quantity=3, product_name=self.p.name)
        order.payment_status = Order.PaymentStatus.PAID
        order.save(update_fields=["payment_status"])
        order.status = Order.Status.CANCELLED
        order.save(update_fields=["status"])

        self.assertEqual(self.stock(self.v_s), 2)
        order.refresh_from_db()
        self.assertFalse(order.stock_restored)

        order.payment_status = Order.PaymentStatus.REFUNDED
        order.save(update_fields=["payment_status"])
        self.assertEqual(self.stock(self.v_s), 5)

    def test_returned_order_and_admin_cancel_action(self):
        self.add(self.s, 2); self.checkout()
        get_user_model().objects.create_superuser("admin", "a@a.com", "pw")
        self.client.login(username="admin", password="pw")
        o = Order.objects.get()
        self.client.post("/admin/orders/order/", {"action": "cancel_orders", "_selected_action": [o.pk]})
        o.refresh_from_db()
        self.assertEqual((o.status, self.stock(self.v_s)), ("cancelled", 5))
        # cancelled orders are final: status becomes read-only in the admin
        self.client.post(f"/admin/orders/order/{o.pk}/change/", {"status": "pending"})
        o.refresh_from_db(); self.assertEqual(o.status, "cancelled")

    def test_manual_admin_order_reserves_stock_and_checks_it(self):
        get_user_model().objects.create_superuser("admin", "a@a.com", "pw")
        self.client.login(username="admin", password="pw")

        def post(qty):
            return self.client.post("/admin/orders/order/add/", {
                "first_name": "x", "last_name": "y", "phone": "09120000001", "country": "IR", "province": "p",
                "city": "c", "address": "z", "status": "pending", "payment_status": "unpaid",
                "payment_method": "cash_on_delivery", "shipping_cost": "0", "currency": "IRT",
                "source": TrafficSource.objects.get(key="phone").pk,
                "items-TOTAL_FORMS": "1", "items-INITIAL_FORMS": "0", "items-MIN_NUM_FORMS": "0",
                "items-MAX_NUM_FORMS": "1000", "items-0-variant": self.v_m.pk, "items-0-product": self.p.pk,
                "items-0-quantity": str(qty),
            })
        self.assertEqual(post(5).status_code, 200)            # more than the 2 in stock: form error
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(post(2).status_code, 302)
        self.assertEqual(self.stock(self.v_m), 0)
        o = Order.objects.get()
        self.assertEqual((o.items.get().size_name, o.items.get().color_name), ("M", "مشکی"))


class CurrencyOrderTests(TestCase):
    def setUp(self):
        # Requests to /en/ or /ar/ leave that language active; don't leak it into later tests.
        self.addCleanup(translation.activate, settings.LANGUAGE_CODE)
        self.p = Product.objects.create(name="شال", price=Decimal("1000000"), discount_percent=10)

    def price(self, currency, amount):
        ProductPrice.objects.create(product=self.p, currency=currency, price=Decimal(amount))

    def add(self, lang):
        return self.client.post(f"/{lang}/cart/add/{self.p.pk}/", {"quantity": 2},
                                headers={"X-Requested-With": "XMLHttpRequest"})

    def test_english_order_is_in_dollars(self):
        self.price("USD", "20.00")
        self.assertEqual(Decimal(self.add("en").json()["total"]), Decimal("36"))
        self.assertContains(self.client.get("/en/cart/"), "36.00\u00a0USD")
        self.assertContains(self.client.get("/en/orders/checkout/"), 'name="currency" value="USD"')
        r = self.client.post("/en/orders/checkout/", {**CUSTOMER, "currency": "USD"})
        order = Order.objects.get()
        self.assertEqual((order.currency, order.total), ("USD", Decimal("36")))
        self.assertContains(self.client.get(r.url), "36.00\u00a0USD")

    def test_arabic_visitor_picks_a_currency(self):
        self.price("OMR", "5.000")
        self.price("KWD", "4.000")
        self.assertEqual(self.add("ar").json()["currency"], "OMR")
        self.client.post("/currency/", {"currency": "KWD", "next": "/ar/cart/"})
        self.assertContains(self.client.get("/ar/cart/"), "٧٫٢٠٠")
        self.client.post("/ar/orders/checkout/", {**CUSTOMER, "currency": "KWD"})
        self.assertEqual(Order.objects.get().currency, "KWD")

    def test_product_without_a_price_in_the_currency_cannot_be_bought(self):
        self.assertEqual(self.add("en").status_code, 400)
        self.add("fa")
        self.assertRedirects(self.client.get("/en/orders/checkout/"), "/en/cart/", fetch_redirect_response=False)
        self.assertEqual(Order.objects.count(), 0)

    def test_currency_change_before_submit_does_not_place_the_order(self):
        self.price("USD", "20.00")
        self.add("en")
        r = self.client.post("/en/orders/checkout/", {**CUSTOMER, "currency": "IRT"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Order.objects.count(), 0)

    def test_currency_switch_rejects_external_redirect(self):
        r = self.client.post("/currency/", {"currency": "KWD", "next": "https://evil.com/"})
        self.assertRedirects(r, "/", fetch_redirect_response=False)
