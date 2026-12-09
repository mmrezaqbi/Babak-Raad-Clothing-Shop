from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from cart.models import Cart
from shop.models import Product

User = get_user_model()
STRONG = "Xr9!pLq2#vB"


class RegisterTests(TestCase):
    url = reverse("accounts:register")

    def post(self, **over):
        data = {"full_name": "Ali Rezaei", "email": "Ali@Example.com", "password": STRONG,
                "confirm_password": STRONG, "terms": "on"}
        data.update(over)
        return self.client.post(self.url, data)

    def test_page_renders(self):
        r = self.client.get(self.url)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'name="full_name"')
        self.assertContains(r, "csrfmiddlewaretoken")

    def test_register_creates_user_and_logs_in(self):
        r = self.post()
        self.assertRedirects(r, reverse("home"), fetch_redirect_response=False)
        u = User.objects.get()
        self.assertEqual((u.username, u.email, u.first_name, u.last_name),
                         ("ali@example.com", "ali@example.com", "Ali", "Rezaei"))
        self.assertTrue(u.check_password(STRONG))
        self.assertEqual(int(self.client.session["_auth_user_id"]), u.pk)

    def test_duplicate_email_rejected_case_insensitive(self):
        self.post()
        self.client.logout()
        r = self.post(email="ALI@example.com")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(User.objects.count(), 1)
        self.assertTrue(r.context["form"].errors["email"])

    def test_password_mismatch_weak_and_terms(self):
        self.assertIn("confirm_password", self.post(confirm_password="other123!X").context["form"].errors)
        self.assertIn("password", self.post(password="12345678", confirm_password="12345678").context["form"].errors)
        self.assertIn("terms", self.post(terms="").context["form"].errors)
        self.assertEqual(User.objects.count(), 0)

    def test_safe_next_is_followed_external_is_not(self):
        r = self.client.post(self.url + "?next=/cart/", {
            "full_name": "A", "email": "a@x.com", "password": STRONG, "confirm_password": STRONG,
            "terms": "on", "next": "/cart/"})
        self.assertRedirects(r, "/cart/", fetch_redirect_response=False)
        self.client.logout()
        r = self.client.post(self.url, {
            "full_name": "B", "email": "b@x.com", "password": STRONG, "confirm_password": STRONG,
            "terms": "on", "next": "https://evil.com/"})
        self.assertRedirects(r, reverse("home"), fetch_redirect_response=False)


class LoginTests(TestCase):
    url = reverse("accounts:login")

    def setUp(self):
        self.user = User.objects.create_user("sara@example.com", "sara@example.com", STRONG, first_name="Sara")

    def test_page_renders(self):
        r = self.client.get(self.url)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'name="email"')

    def test_login_with_email_any_case(self):
        r = self.client.post(self.url, {"email": "SARA@example.com", "password": STRONG, "remember": "on"})
        self.assertRedirects(r, reverse("home"), fetch_redirect_response=False)
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.user.pk)
        self.assertFalse(self.client.session.get_expire_at_browser_close())

    def test_without_remember_session_ends_with_browser(self):
        self.client.post(self.url, {"email": "sara@example.com", "password": STRONG})
        self.assertTrue(self.client.session.get_expire_at_browser_close())

    def test_username_is_rejected_on_site_login(self):
        User.objects.create_user("admin", "boss@example.com", STRONG)
        r = self.client.post(self.url, {"email": "admin", "password": STRONG})
        self.assertEqual(r.status_code, 200)
        self.assertIn("email", r.context["form"].errors)
        self.assertNotIn("_auth_user_id", self.client.session)
        r = self.client.post(self.url, {"email": "boss@example.com", "password": STRONG})
        self.assertEqual(r.status_code, 302)

    def test_admin_panel_still_uses_username(self):
        User.objects.create_superuser("admin", "boss@example.com", STRONG)
        r = self.client.post(reverse("admin:login"), {"username": "admin", "password": STRONG,
                                                       "next": reverse("admin:index")})
        self.assertRedirects(r, reverse("admin:index"), fetch_redirect_response=False)

    def test_wrong_password_and_inactive(self):
        r = self.client.post(self.url, {"email": "sara@example.com", "password": "nope"})
        self.assertEqual(r.status_code, 200)
        self.assertIn("اشتباه", str(r.context["form"].non_field_errors()))
        self.user.is_active = False; self.user.save()
        r = self.client.post(self.url, {"email": "sara@example.com", "password": STRONG})
        self.assertIn("غیرفعال", str(r.context["form"].non_field_errors()))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_logged_in_user_is_redirected_away(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(self.url).status_code, 302)

    def test_guest_cart_merges_on_login(self):
        p = Product.objects.create(name="شال", price=Decimal("500"))
        self.client.post(reverse("cart:add", args=[p.pk]), {"quantity": 2})
        self.client.post(self.url, {"email": "sara@example.com", "password": STRONG})
        self.assertEqual(self.user.cart.items.get().quantity, 2)
        self.assertFalse(Cart.objects.filter(user__isnull=True).exists())

    def test_logout_requires_post(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)
        r = self.client.post(reverse("accounts:logout"))
        self.assertRedirects(r, reverse("home"), fetch_redirect_response=False)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_header_shows_auth_links(self):
        r = self.client.get(reverse("home"))
        self.assertContains(r, reverse("accounts:login"))
        self.client.force_login(self.user)
        r = self.client.get(reverse("home"))
        self.assertContains(r, reverse("accounts:logout"))
