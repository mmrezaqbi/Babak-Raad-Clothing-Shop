from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse

from orders.models import Order


def make_order(**kw):
    data = dict(
        first_name="علی", last_name="رضایی", phone="09120000000", country="IR", province="تهران", city="تهران",
        address="خیابان آزادی، کوچه گلها", address_line2="پلاک ۱۲ واحد ۳", postal_code="1234567890",
        total=Decimal("1250000"), currency="IRT",
    )
    data.update(kw)
    return Order.objects.create(**data)


class AddressLabelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.admin = User.objects.create_superuser("boss", "boss@example.com", "pw")
        cls.order = make_order()

    def url(self, order=None):
        return reverse("admin:orders_order_print_address", args=[(order or self.order).pk])

    def test_single_label_is_6x4_and_has_the_address(self):
        self.client.force_login(self.admin)
        response = self.client.get(self.url())
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        self.assertIn("size: 6in 4in", html)
        self.assertIn("margin: 0", html)
        for text in ("علی رضایی", "09120000000", "خیابان آزادی، کوچه گلها", "پلاک ۱۲ واحد ۳", "1234567890", self.order.number):
            self.assertIn(text, html)
        self.assertEqual(html.count('<section class="label'), 1)

    def test_domestic_order_hides_country_and_foreign_order_shows_it(self):
        self.client.force_login(self.admin)
        self.assertNotIn("Iran", self.client.get(self.url()).content.decode())
        foreign = make_order(country="OM", province="مسقط", city="مطرح")
        html = self.client.get(self.url(foreign)).content.decode()
        self.assertIn("مطرح", html)
        self.assertTrue("Oman" in html or "عمان" in html)

    def test_cash_on_delivery_shows_amount_unless_paid(self):
        self.client.force_login(self.admin)
        cod = make_order(payment_method=Order.PaymentMethod.COD)
        self.assertIn("پرداخت در محل", self.client.get(self.url(cod)).content.decode())
        self.assertIn("۱٬۲۵۰٬۰۰۰", self.client.get(self.url(cod)).content.decode())
        paid = make_order(payment_method=Order.PaymentMethod.COD, payment_status=Order.PaymentStatus.PAID)
        self.assertNotIn('class="cod"', self.client.get(self.url(paid)).content.decode())
        self.assertNotIn('class="cod"', self.client.get(self.url()).content.decode())   # online payment

    def test_customer_text_is_escaped(self):
        self.client.force_login(self.admin)
        evil = make_order(address="<script>alert(1)</script>", first_name="<b>x</b>")
        html = self.client.get(self.url(evil)).content.decode()
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html)
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", html)

    def test_long_address_gets_the_compact_layout(self):
        self.client.force_login(self.admin)
        long_order = make_order(address="خیابان " * 20)
        self.assertIn('class="label long"', self.client.get(self.url(long_order)).content.decode())
        self.assertNotIn('class="label long"', self.client.get(self.url()).content.decode())

    def test_missing_order_is_404(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("admin:orders_order_print_address", args=[999999])).status_code, 404)

    def test_anonymous_is_sent_to_login(self):
        response = self.client.get(self.url())
        self.assertEqual(response.status_code, 302)
        self.assertIn("login", response["Location"])

    def test_staff_without_order_permission_is_denied(self):
        staff = get_user_model().objects.create_user("clerk", "clerk@example.com", "pw", is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.client.get(self.url()).status_code, 403)

    def test_staff_with_view_permission_can_print(self):
        staff = get_user_model().objects.create_user("viewer", "viewer@example.com", "pw", is_staff=True)
        staff.user_permissions.add(Permission.objects.get(codename="view_order"))
        self.client.force_login(staff)
        self.assertEqual(self.client.get(self.url()).status_code, 200)

    def test_bulk_action_prints_one_label_per_selected_order(self):
        self.client.force_login(self.admin)
        second = make_order(first_name="سارا", last_name="احمدی")
        response = self.client.post(reverse("admin:orders_order_changelist"), {
            "action": "print_address_labels",
            "_selected_action": [self.order.pk, second.pk],
        })
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        self.assertEqual(html.count('<section class="label'), 2)
        self.assertIn("علی رضایی", html)
        self.assertIn("سارا احمدی", html)

    def test_buttons_are_shown_in_the_list_and_on_the_order_page(self):
        self.client.force_login(self.admin)
        link = self.url()
        self.assertContains(self.client.get(reverse("admin:orders_order_changelist")), link)
        self.assertContains(self.client.get(reverse("admin:orders_order_change", args=[self.order.pk])), link)
        self.assertNotContains(self.client.get(reverse("admin:orders_order_add")), "print-address")


class PanelAddressLabelTests(TestCase):
    """The same labels from the /panel/ screens (Orders)."""

    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.admin = User.objects.create_superuser("boss2", "boss2@example.com", "pw")
        cls.order = make_order()
        cls.second = make_order(first_name="سارا", last_name="احمدی")

    def test_single_label_from_the_panel(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse("dashboard:order_label", args=[self.order.pk]))
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        self.assertIn("size: 6in 4in", html)
        self.assertIn("علی رضایی", html)
        self.assertEqual(html.count('<section class="label'), 1)

    def test_several_labels_from_the_panel(self):
        self.client.force_login(self.admin)
        url = reverse("dashboard:order_labels") + f"?ids={self.order.pk},{self.second.pk},abc"
        html = self.client.get(url).content.decode()
        self.assertEqual(html.count('<section class="label'), 2)
        self.assertEqual(self.client.get(reverse("dashboard:order_labels")).status_code, 404)
        self.assertEqual(self.client.get(reverse("dashboard:order_label", args=[999999])).status_code, 404)

    def test_panel_requires_staff_and_order_permission(self):
        url = reverse("dashboard:order_label", args=[self.order.pk])
        self.assertEqual(self.client.get(url).status_code, 302)
        staff = get_user_model().objects.create_user("clerk2", "clerk2@example.com", "pw", is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_buttons_are_shown_in_the_panel_list_and_order_form(self):
        self.client.force_login(self.admin)
        one = reverse("dashboard:order_label", args=[self.order.pk])
        listing = self.client.get(reverse("dashboard:list", args=["orders"]))
        self.assertContains(listing, one)
        self.assertContains(listing, reverse("dashboard:order_labels") + "?ids=")
        self.assertContains(self.client.get(reverse("dashboard:edit", args=["orders", self.order.pk])), one)
