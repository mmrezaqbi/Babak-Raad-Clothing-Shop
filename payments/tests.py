"""Settlement settings, checkout and the bank round trip (the bank itself is faked)."""
import json
from decimal import Decimal
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import translation

from orders.models import Order
from orders.tests import CUSTOMER
from shop.models import Product

from .models import PaymentGateway, PaymentSettings, PaymentTransaction

TRANSPORT = "payments.providers.urllib_transport"


def answers(*items):
    return mock.patch(TRANSPORT, side_effect=[(200, json.dumps(i)) for i in items])


STARTED = {"data": {"code": 100, "authority": "A1"}}
VERIFIED = {"data": {"code": 100, "ref_id": 5551}}


class PaymentTests(TestCase):
    def setUp(self):
        translation.activate("fa")
        self.product = Product.objects.create(name="پیراهن", price=Decimal("200000"))
        self.gateway = PaymentGateway.objects.create(provider="zarinpal", merchant_id="m" * 36, is_active=True)
        self.client.post(reverse("cart:add", args=[self.product.pk]), {"quantity": 1})

    def mode(self, value):
        config = PaymentSettings.load()
        config.mode = value
        config.save()

    def checkout(self, method="online"):
        return self.client.post(reverse("orders:checkout"), {**CUSTOMER, "payment_method": method})

    def back(self, tx, **params):
        return self.client.get(reverse("payments:callback", args=[tx.key]), params)

    def test_cash_on_delivery_mode_refuses_online(self):
        self.mode("cod")
        self.assertEqual(self.checkout("online").status_code, 200)
        self.assertFalse(Order.objects.exists())
        self.assertEqual(self.checkout("cash_on_delivery").status_code, 302)

    def test_online_mode_goes_straight_to_the_bank_and_settles(self):
        self.mode("online")
        with answers(STARTED, VERIFIED):
            response = self.checkout()
            self.assertContains(response, "StartPay/A1")
            tx = PaymentTransaction.objects.get()
            self.assertEqual(tx.amount, 200000)
            self.back(tx, Status="OK", Authority="A1")
        order = Order.objects.get()
        self.assertEqual((order.payment_status, order.status), ("paid", "processing"))
        self.assertIsNotNone(order.paid_at)
        self.assertContains(self.client.get(reverse("orders:confirmation", args=[order.token])), "5551")

    def test_a_second_callback_changes_nothing(self):
        with answers(STARTED, VERIFIED) as bank:
            self.checkout()
            tx = PaymentTransaction.objects.get()
            self.back(tx, Status="OK")
            self.back(tx, Status="NOK")
        self.assertEqual(bank.call_count, 2)
        self.assertEqual(Order.objects.get().payment_status, "paid")

    def test_cancelled_payment(self):
        with answers(STARTED):
            self.checkout()
            self.back(PaymentTransaction.objects.get(), Status="NOK")
        self.assertEqual(Order.objects.get().payment_status, "failed")

    def test_unreachable_gateway_keeps_the_order(self):
        with mock.patch(TRANSPORT, return_value=(503, "")):
            response = self.checkout()
        order = Order.objects.get()
        self.assertRedirects(response, reverse("orders:confirmation", args=[order.token]))
        self.assertEqual(order.payment_status, "unpaid")

    def test_online_without_a_gateway_blocks_checkout(self):
        self.mode("online")
        self.gateway.is_active = False
        self.gateway.save()
        self.assertRedirects(self.checkout(), reverse("cart:detail"))

    def test_foreign_currency_never_gets_a_gateway(self):
        config = PaymentSettings.load()
        config.mode = "online"
        self.assertEqual(config.options("USD"), (["cash_on_delivery"], []))
        config.cod_for_foreign_currency = False
        self.assertEqual(config.options("USD"), ([], []))

    def test_panel_never_shows_and_keeps_secrets(self):
        self.gateway.password = "top-secret"
        self.gateway.save()
        self.client.force_login(get_user_model().objects.create_superuser("boss", "b@x.com", "pw-123456!"))
        url = reverse("dashboard:edit", args=["payment-gateways", self.gateway.pk])
        self.assertNotContains(self.client.get(url), "top-secret")
        self.client.post(url, {"provider": "zarinpal", "merchant_id": "new", "order": 0, "is_active": "on",
                               "password": ""})
        self.gateway.refresh_from_db()
        self.assertEqual((self.gateway.merchant_id, self.gateway.password), ("new", "top-secret"))

    def test_panel_payment_pages_are_for_superusers(self):
        staff = get_user_model().objects.create_user("staff", "s@x.com", "pw-123456!", is_staff=True)
        self.client.force_login(staff)
        for key in ("payment-settings", "payment-gateways", "payment-transactions"):
            self.assertEqual(self.client.get(reverse("dashboard:list", args=[key])).status_code, 403)
