from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from orders.models import Order, ShippingMethod, ShippingRate
from shop.models import Product


CUSTOMER = {
    "first_name": "Ali", "last_name": "Test", "phone": "+989120000000", "email": "",
    "country": "IR", "province": "Tehran", "city": "Tehran", "address": "Main street",
    "address_line2": "", "postal_code": "", "note": "", "payment_method": "cash_on_delivery",
}


class ShippingCheckoutTests(TestCase):
    def setUp(self):
        self.product = Product.objects.create(name="Jacket", price=Decimal("1000"), discount_percent=20)
        self.method = ShippingMethod.objects.create(
            name="ارسال سریع", name_en="Express", name_ar="شحن سريع",
            description="ارسال فوری", description_en="Fast dispatch", description_ar="إرسال سريع",
            delivery_time="۱ تا ۲ روز", delivery_time_en="1–2 days", delivery_time_ar="يوم إلى يومين",
            enabled_languages=["fa", "en", "ar"], countries="IR", is_active=True, order=5,
        )
        ShippingRate.objects.create(method=self.method, currency="IRT", price=Decimal("125"),
                                   free_shipping_over=Decimal("2000"))
        self.client.post(reverse("cart:add", args=[self.product.pk]), {"quantity": 2})

    def checkout(self, extra=None):
        return self.client.post(reverse("orders:checkout"), {**CUSTOMER, "shipping_method": self.method.pk, **(extra or {})})

    def test_selected_method_rate_is_added_to_total_and_snapshotted(self):
        response = self.checkout()
        order = Order.objects.get()
        self.assertRedirects(response, reverse("orders:confirmation", args=[order.token]))
        self.assertEqual(order.shipping_method, self.method)
        self.assertEqual(order.shipping_method_name, "ارسال سریع")
        self.assertEqual(order.shipping_delivery_time, "۱ تا ۲ روز")
        self.assertEqual((order.shipping_cost, order.total), (Decimal("125"), Decimal("1725")))
        self.method.name = "نامی تازه"
        self.method.save()
        order.refresh_from_db()
        self.assertEqual(order.shipping_method_name, "ارسال سریع")

    def test_free_shipping_threshold_uses_discounted_merchandise_total(self):
        ShippingRate.objects.filter(method=self.method, currency="IRT").update(free_shipping_over=Decimal("1500"))
        self.checkout()
        order = Order.objects.get()
        self.assertEqual(order.subtotal - order.discount_total, Decimal("1600"))
        self.assertEqual((order.shipping_cost, order.total), (Decimal("0"), Decimal("1600")))

    def test_destination_restriction_is_checked_server_side(self):
        response = self.checkout({"country": "OM"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Order.objects.count(), 0)
        self.assertIn("shipping_method", response.context["form"].errors)

    def test_inactive_method_cannot_be_posted(self):
        self.method.is_active = False
        self.method.save()
        response = self.checkout()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Order.objects.count(), 0)

    def test_tracking_number_and_public_tracking_link_are_shown(self):
        self.checkout()
        order = Order.objects.get()
        order.tracking_number = "ZX123456"
        order.tracking_url = "https://carrier.example/track/ZX123456"
        order.status = Order.Status.SHIPPED
        order.save()
        order.refresh_from_db()
        self.assertIsNotNone(order.shipped_at)
        page = self.client.get(reverse("orders:confirmation", args=[order.token]))
        self.assertContains(page, "ZX123456")
        self.assertContains(page, "https://carrier.example/track/ZX123456")
