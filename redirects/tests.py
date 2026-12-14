from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from shop.models import Category, Product

from .models import NotFound, Redirect


def rule(old, new, **kw):
    obj = Redirect(old_path=old, new_path=new, **kw)
    obj.full_clean()
    obj.save()
    return obj


class RuleTests(TestCase):
    def test_301_302_and_tracking_parameters(self):
        rule("/fa/product/old/", "/fa/shop/")
        rule("/fa/product/tmp/", "/fa/about/", status_code=302)
        self.assertRedirects(self.client.get("/fa/product/old/?utm_source=ig"), "/fa/shop/?utm_source=ig",
                             status_code=301, fetch_redirect_response=False)
        self.assertEqual(self.client.get("/fa/product/tmp/").status_code, 302)
        self.assertEqual(Redirect.objects.get(old_path="/fa/product/old/").hits, 1)

    def test_neutral_rule_keeps_language_and_persian_address(self):
        rule("/product/%D9%82%D8%AF%DB%8C%D9%85/", "/shop/")          # pasted %-encoded from the browser
        self.assertEqual(Redirect.objects.get().old_path, "/product/قدیم/")
        self.assertEqual(self.client.get("/en/product/قدیم/")["Location"], "/en/shop/")

    def test_loops_are_rejected(self):
        rule("/product/a/", "/product/b/")
        rule("/product/b/", "/product/c/")
        for old, new in (("/product/c/", "/product/a/"), ("/product/c/", "/fa/product/a/"), ("/x/", "/x")):
            with self.assertRaises(ValidationError, msg=new):
                rule(old, new)

    def test_no_chains(self):
        rule("/product/a/", "/product/b/")
        rule("/product/b/", "/product/c/")
        self.assertEqual(Redirect.objects.get(old_path="/product/a/").new_path, "/product/c/")
        rule("/fa/product/c/", "/fa/shop/")                            # a language rule on top
        self.assertEqual(self.client.get("/fa/product/a/")["Location"], "/fa/shop/")
        self.assertEqual(self.client.get("/en/product/a/")["Location"], "/en/product/c/")

    def test_live_pages_and_inactive_rules_are_left_alone(self):
        rule("/fa/about/", "/fa/shop/")
        rule("/fa/product/off/", "/fa/shop/", is_active=False)
        self.assertEqual(self.client.get("/fa/about/").status_code, 200)
        self.assertEqual(self.client.get("/fa/product/off/").status_code, 404)

    def test_private_and_bad_addresses(self):
        for old, new in (("/panel/x/", "/shop/"), ("/fa/", "/shop/"), ("/a/", "javascript:alert(1)"),
                         ("https://other.com/a/", "/shop/")):
            with self.assertRaises(ValidationError, msg=old + new):
                rule(old, new)


class SlugChangeTests(TestCase):
    def test_product_rename_and_back(self):
        product = Product.objects.create(name="love", price=1, slug="love-tracksuit")
        product.slug = "new-name"
        product.save()
        self.assertEqual(self.client.get("/fa/product/love-tracksuit/")["Location"], "/fa/product/new-name/")
        product.slug = "third"
        product.save()
        self.assertEqual(self.client.get("/ar/product/love-tracksuit/")["Location"], "/ar/product/third/")
        product.slug = "love-tracksuit"
        product.save()
        self.assertEqual(self.client.get("/fa/product/love-tracksuit/").status_code, 200)
        self.assertEqual(self.client.get("/fa/product/third/")["Location"], "/fa/product/love-tracksuit/")

    def test_category_rename(self):
        category = Category.objects.create(name="a", slug="old-cat")
        category.slug = "new-cat"
        category.save()
        self.assertEqual(self.client.get("/fa/shop/?category=old-cat")["Location"], "/fa/shop/?category=new-cat")
        self.assertEqual(self.client.get("/fa/shop/?category=new-cat").status_code, 200)
        self.assertEqual(self.client.get("/fa/shop/").status_code, 200)


class NotFoundTests(TestCase):
    def test_recorded_then_converted(self):
        for _ in range(2):
            self.client.get("/fa/product/gone/", HTTP_REFERER="https://g.com/search?q=secret")
        self.client.get("/fa/wp-login.php")
        entry = NotFound.objects.get()
        self.assertEqual((entry.path, entry.hits, entry.referrer), ("/fa/product/gone/", 2, "g.com/search"))

        self.client.force_login(get_user_model().objects.create_superuser("a", "a@e.com", "pass-12345-word"))
        listing = self.client.get(reverse("dashboard:list", args=["not-found"]))
        self.assertContains(listing, "?old=%2Ffa%2Fproduct%2Fgone%2F")
        form = self.client.get(reverse("dashboard:new", args=["redirects"]) + "?old=%2Ffa%2Fproduct%2Fgone%2F")
        self.assertContains(form, 'value="/fa/product/gone/"')
        r = self.client.post(reverse("dashboard:new", args=["redirects"]),
                             {"old_path": "/fa/product/gone/", "new_path": "/fa/shop/", "status_code": "301",
                              "is_active": "on"})
        self.assertEqual(r.status_code, 302)
        self.assertFalse(NotFound.objects.exists())
        self.assertEqual(self.client.get("/fa/product/gone/")["Location"], "/fa/shop/")
        self.assertEqual(self.client.get(reverse("dashboard:list", args=["redirects"])).status_code, 200)
        self.assertEqual(self.client.get(reverse("dashboard:edit", args=["redirects", Redirect.objects.get().pk])).status_code, 200)
