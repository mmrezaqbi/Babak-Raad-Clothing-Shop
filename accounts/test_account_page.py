from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from cart.models import Cart
from orders.models import Order, OrderItem
from shop.models import Product, Review
from wishlist.models import WishlistItem

from .models import Address, Profile

User = get_user_model()
STRONG = "Xr9!pLq2#vB"
NEW_STRONG = "Zt7#kMw4!qD"

ADDRESS = {
    "label": "خانه", "full_name": "سارا احمدی", "phone": "09120000000", "country": "IR",
    "province": "تهران", "city": "تهران", "address": "خیابان آزادی", "address_line2": "واحد ۴",
    "postal_code": "",
}


def make_order(user, status=Order.Status.PENDING, **over):
    data = dict(first_name="سارا", last_name="احمدی", phone="09120000000", province="تهران", city="تهران",
                address="خیابان آزادی", user=user, status=status, subtotal=Decimal("1000"), total=Decimal("1000"))
    data.update(over)
    return Order.objects.create(**data)


class AccountBase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("sara@example.com", "sara@example.com", STRONG,
                                             first_name="Sara", last_name="Ahmadi")
        self.other = User.objects.create_user("bob@example.com", "bob@example.com", STRONG)
        self.client.force_login(self.user)
        self.url = reverse("accounts:account")


class AccountPageTests(AccountBase):
    def test_login_required(self):
        self.client.logout()
        r = self.client.get(self.url)
        self.assertEqual(r.status_code, 302)
        self.assertIn(reverse("accounts:login"), r["Location"])

    def test_page_renders_for_empty_account(self):
        r = self.client.get(self.url)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Sara Ahmadi")

    def test_active_tab_from_query(self):
        self.assertEqual(self.client.get(self.url, {"tab": "addresses"}).context["active_tab"], "addresses")
        self.assertEqual(self.client.get(self.url, {"tab": "bogus"}).context["active_tab"], "orders")

    def test_only_own_orders_are_listed(self):
        mine, theirs = make_order(self.user), make_order(self.other)
        r = self.client.get(self.url)
        self.assertContains(r, mine.number)
        self.assertNotContains(r, theirs.number)

    def test_order_filter_search_and_items(self):
        shipped = make_order(self.user, Order.Status.SHIPPED)
        pending = make_order(self.user)
        OrderItem.objects.create(order=shipped, product_name="شال ابریشمی", unit_price=Decimal("500"), quantity=2)
        r = self.client.get(self.url, {"status": "shipped"})
        self.assertContains(r, shipped.number)
        self.assertNotContains(r, pending.number)
        r = self.client.get(self.url, {"q": "ابریشمی"})
        self.assertContains(r, shipped.number)
        self.assertNotContains(r, pending.number)
        self.assertEqual(r.context["orders"][0].items_count, 2)

    def test_orders_are_paginated(self):
        for _ in range(7):
            make_order(self.user)
        r = self.client.get(self.url)
        self.assertEqual(len(r.context["orders"]), 5)
        self.assertEqual(len(self.client.get(self.url, {"page": 2}).context["orders"]), 2)

    def test_wishlist_tab_reads_database(self):
        p = Product.objects.create(name="کیف", price=Decimal("900"))
        WishlistItem.objects.create(user=self.user, product=p)
        r = self.client.get(self.url)
        self.assertEqual([e["card"].product for e in r.context["wishlist_entries"]], [p])


class ProfileSettingsTests(AccountBase):
    def test_update_profile_saves_name_email_phone(self):
        r = self.client.post(reverse("accounts:profile_update"), {
            "first_name": "Sarah", "last_name": "A", "email": "New@Example.com",
            "phone": "+98 912 000 0000", "current_password": STRONG})
        self.assertRedirects(r, f"{self.url}?tab=settings", fetch_redirect_response=False)
        self.user.refresh_from_db()
        self.assertEqual((self.user.first_name, self.user.email, self.user.username),
                         ("Sarah", "new@example.com", "new@example.com"))
        self.assertEqual(Profile.for_user(self.user).phone, "+98 912 000 0000")

    def test_email_must_be_unique(self):
        r = self.client.post(reverse("accounts:profile_update"), {
            "first_name": "Sara", "email": "bob@example.com", "phone": "", "current_password": STRONG})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.context["profile_form"].errors["email"])

    def test_email_change_requires_the_current_password(self):
        url = reverse("accounts:profile_update")
        for password in ("", "wrong-password"):
            response = self.client.post(url, {
                "first_name": "Sara", "email": "new@example.com", "phone": "", "current_password": password,
            })
            self.assertEqual(response.status_code, 200)
            self.assertIn("current_password", response.context["profile_form"].errors)
            self.user.refresh_from_db()
            self.assertEqual(self.user.email, "sara@example.com")

    def test_email_over_username_limit_is_rejected_by_registration_form(self):
        from accounts.forms import RegisterForm
        data = {
            "full_name": "A Person", "email": "a" * 142 + "@example.com",
            "password": STRONG, "confirm_password": STRONG, "terms": "on",
        }
        self.assertFalse(RegisterForm(data).is_valid())

    def test_staff_keep_their_username(self):
        admin = User.objects.create_user("boss", "boss@example.com", STRONG, is_staff=True)
        self.client.force_login(admin)
        self.client.post(reverse("accounts:profile_update"), {
            "first_name": "B", "email": "b2@example.com", "current_password": STRONG})
        admin.refresh_from_db()
        self.assertEqual((admin.username, admin.email), ("boss", "b2@example.com"))

    def test_preferences_are_saved(self):
        self.client.post(reverse("accounts:preferences_update"), {"email_promotions": "on"})
        p = Profile.for_user(self.user)
        self.assertEqual((p.email_order_updates, p.email_promotions, p.email_newsletter), (False, True, False))

    def test_password_change_keeps_session(self):
        r = self.client.post(reverse("accounts:password_change"), {
            "old_password": STRONG, "new_password1": NEW_STRONG, "new_password2": NEW_STRONG})
        self.assertRedirects(r, f"{self.url}?tab=settings", fetch_redirect_response=False)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(NEW_STRONG))
        self.assertEqual(self.client.get(self.url).status_code, 200)

    def test_password_change_wrong_old_password(self):
        r = self.client.post(reverse("accounts:password_change"), {
            "old_password": "nope", "new_password1": NEW_STRONG, "new_password2": NEW_STRONG})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.context["password_form"].errors["old_password"])

    def test_delete_account_needs_password_and_keeps_orders(self):
        order = make_order(self.user)
        url = reverse("accounts:account_delete")
        r = self.client.post(url, {"password": "nope", "confirm": "on"})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())
        r = self.client.post(url, {"password": STRONG, "confirm": "on"})
        self.assertEqual(r.status_code, 302)
        self.assertFalse(User.objects.filter(pk=self.user.pk).exists())
        order.refresh_from_db()
        self.assertIsNone(order.user)

    def test_staff_cannot_delete_account_here(self):
        admin = User.objects.create_user("boss", "boss@example.com", STRONG, is_staff=True)
        self.client.force_login(admin)
        self.client.post(reverse("accounts:account_delete"), {"password": STRONG, "confirm": "on"})
        self.assertTrue(User.objects.filter(pk=admin.pk).exists())

    def test_actions_require_post(self):
        for name in ("profile_update", "preferences_update", "password_change", "account_delete", "address_add"):
            self.assertEqual(self.client.get(reverse(f"accounts:{name}")).status_code, 405, name)


class AddressTests(AccountBase):
    def test_first_address_becomes_default_and_default_moves(self):
        add = reverse("accounts:address_add")
        self.client.post(add, ADDRESS)
        self.client.post(add, {**ADDRESS, "label": "محل کار"})
        first, second = Address.objects.order_by("pk")
        self.assertTrue(first.is_default)
        self.assertFalse(second.is_default)
        self.client.post(reverse("accounts:address_default", args=[second.pk]))
        first.refresh_from_db(); second.refresh_from_db()
        self.assertEqual((first.is_default, second.is_default), (False, True))

    def test_new_address_ticked_default_replaces_old_default(self):
        add = reverse("accounts:address_add")
        self.client.post(add, ADDRESS)
        self.client.post(add, {**ADDRESS, "label": "دوم", "is_default": "on"})
        self.assertEqual(Address.objects.filter(user=self.user, is_default=True).get().label, "دوم")

    def test_invalid_address_rerenders_with_errors(self):
        r = self.client.post(reverse("accounts:address_add"), {**ADDRESS, "city": ""})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.context["address_add_form"].errors["city"])
        self.assertEqual(Address.objects.count(), 0)

    def test_edit_and_delete_promotes_next_default(self):
        a = Address.objects.create(user=self.user, **{**ADDRESS, "is_default": True})
        b = Address.objects.create(user=self.user, **{**ADDRESS, "label": "دوم"})
        self.client.post(reverse("accounts:address_edit", args=[a.pk]), {**ADDRESS, "city": "کرج"})
        a.refresh_from_db()
        self.assertEqual((a.city, a.is_default), ("کرج", True))
        self.client.post(reverse("accounts:address_delete", args=[a.pk]))
        b.refresh_from_db()
        self.assertTrue(b.is_default)

    def test_other_users_address_is_untouchable(self):
        theirs = Address.objects.create(user=self.other, **ADDRESS)
        for name in ("address_edit", "address_delete", "address_default"):
            r = self.client.post(reverse(f"accounts:{name}", args=[theirs.pk]), ADDRESS)
            self.assertEqual(r.status_code, 404, name)
        self.assertTrue(Address.objects.filter(pk=theirs.pk).exists())


class ReviewTests(AccountBase):
    def setUp(self):
        super().setUp()
        self.product = Product.objects.create(name="کیف", price=Decimal("900"))
        self.review = Review.objects.create(product=self.product, user=self.user, name="Sara", rating=5,
                                            body="عالی بود", status=Review.Status.APPROVED)

    def test_edit_review_resets_approval(self):
        r = self.client.post(reverse("accounts:review_edit", args=[self.review.pk]),
                             {"rating": "4", "title": "خوب", "body": "نسبتاً خوب بود"})
        self.assertRedirects(r, f"{self.url}?tab=reviews", fetch_redirect_response=False)
        self.review.refresh_from_db()
        self.assertEqual((self.review.rating, self.review.status), (4, Review.Status.PENDING))

    def test_invalid_edit_changes_nothing(self):
        self.client.post(reverse("accounts:review_edit", args=[self.review.pk]), {"rating": "9", "body": "x"})
        self.review.refresh_from_db()
        self.assertEqual(self.review.rating, 5)

    def test_delete_review_and_ownership(self):
        theirs = Review.objects.create(product=self.product, user=self.other, name="Bob", rating=3, body="معمولی")
        self.assertEqual(self.client.post(reverse("accounts:review_delete", args=[theirs.pk])).status_code, 404)
        self.client.post(reverse("accounts:review_delete", args=[self.review.pk]))
        self.assertFalse(Review.objects.filter(pk=self.review.pk).exists())
        self.assertTrue(Review.objects.filter(pk=theirs.pk).exists())


class CartShortcutTests(AccountBase):
    def test_reorder_puts_items_in_cart(self):
        p = Product.objects.create(name="شال", price=Decimal("500"))
        order = make_order(self.user, Order.Status.DELIVERED)
        OrderItem.objects.create(order=order, product=p, quantity=2)
        r = self.client.post(reverse("accounts:order_reorder", args=[order.pk]))
        self.assertRedirects(r, reverse("cart:detail"), fetch_redirect_response=False)
        self.assertEqual(Cart.objects.get(user=self.user).items.get().quantity, 2)

    def test_reorder_of_someone_elses_order_is_404(self):
        order = make_order(self.other)
        self.assertEqual(self.client.post(reverse("accounts:order_reorder", args=[order.pk])).status_code, 404)

    def test_wishlist_add_all_skips_products_that_need_options(self):
        p = Product.objects.create(name="شال", price=Decimal("500"))
        WishlistItem.objects.create(user=self.user, product=p)
        r = self.client.post(reverse("accounts:wishlist_add_all"))
        self.assertRedirects(r, reverse("cart:detail"), fetch_redirect_response=False)
        self.assertEqual(Cart.objects.get(user=self.user).items.get().product, p)
