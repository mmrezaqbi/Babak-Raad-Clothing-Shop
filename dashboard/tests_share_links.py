from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from shop.models import Product


@override_settings(SITE_URL="https://shop.example")
class ShareProductLinksTests(TestCase):
    def test_lists_only_active_products_with_persian_links(self):
        Product.objects.create(name="پیراهن کتان", price=1)
        Product.objects.create(name="مخفی", price=1, is_active=False)
        self.client.force_login(get_user_model().objects.create_superuser("boss", password="x-Pass-12345"))
        r = self.client.get(reverse("dashboard:list", args=["products"]))
        self.assertEqual(r.context["share_text"], "پیراهن کتان\nhttps://shop.example/fa/product/پیراهن-کتان/")
        self.assertContains(r, 'id="copyLinks"')
        r = self.client.get(reverse("dashboard:list", args=["colors"]))
        self.assertNotContains(r, 'id="copyLinks"')
