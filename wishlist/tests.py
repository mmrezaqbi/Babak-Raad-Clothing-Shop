from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from shop.models import Product

from .models import WishlistItem
from .service import COMPARE_MAX

User = get_user_model()
AJAX = {"HTTP_X_REQUESTED_WITH": "XMLHttpRequest"}


class WishlistTests(TestCase):
    def setUp(self):
        self.p = Product.objects.create(name="شال", price=Decimal("1000"))

    def test_guest_toggle_adds_and_removes(self):
        url = reverse("wishlist:toggle", args=[self.p.pk])
        data = self.client.post(url, **AJAX).json()
        self.assertTrue(data["active"])
        self.assertEqual(data["wishlist_count"], 1)
        self.assertContains(self.client.get(reverse("wishlist:list")), "شال")
        data = self.client.post(url, **AJAX).json()
        self.assertFalse(data["active"])
        self.assertEqual(data["wishlist_count"], 0)

    def test_user_wishlist_is_stored_in_database(self):
        user = User.objects.create_user("sara", "sara@example.com", "pass-12345-xyz")
        self.client.force_login(user)
        self.client.post(reverse("wishlist:toggle", args=[self.p.pk]), **AJAX)
        self.assertTrue(WishlistItem.objects.filter(user=user, product=self.p).exists())

    def test_guest_wishlist_is_merged_on_login(self):
        self.client.post(reverse("wishlist:toggle", args=[self.p.pk]), **AJAX)
        user = User.objects.create_user("sara", "sara@example.com", "pass-12345-xyz")
        self.client.force_login(user)
        self.assertTrue(WishlistItem.objects.filter(user=user, product=self.p).exists())

    def test_inactive_product_cannot_be_added(self):
        self.p.is_active = False
        self.p.save()
        r = self.client.post(reverse("wishlist:toggle", args=[self.p.pk]), **AJAX)
        self.assertEqual(r.status_code, 404)

    def test_toggle_requires_post(self):
        self.assertEqual(self.client.get(reverse("wishlist:toggle", args=[self.p.pk])).status_code, 405)


class CompareTests(TestCase):
    def setUp(self):
        self.products = [Product.objects.create(name=f"محصول {i}", price=Decimal("100")) for i in range(COMPARE_MAX + 1)]

    def test_compare_is_limited(self):
        for p in self.products[:COMPARE_MAX]:
            r = self.client.post(reverse("wishlist:compare_toggle", args=[p.pk]), **AJAX)
            self.assertTrue(r.json()["ok"])
        r = self.client.post(reverse("wishlist:compare_toggle", args=[self.products[-1].pk]), **AJAX)
        self.assertEqual(r.status_code, 409)
        self.assertFalse(r.json()["ok"])
        self.assertEqual(r.json()["compare_count"], COMPARE_MAX)

    def test_compare_page_lists_products_and_clear_empties_it(self):
        self.client.post(reverse("wishlist:compare_toggle", args=[self.products[0].pk]), **AJAX)
        self.assertContains(self.client.get(reverse("wishlist:compare")), "محصول 0")
        self.client.post(reverse("wishlist:compare_clear"))
        self.assertNotContains(self.client.get(reverse("wishlist:compare")), "محصول 0")
