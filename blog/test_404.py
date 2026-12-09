from django.test import TestCase


class NotFoundPageTests(TestCase):
    """templates/404.html is used for every unknown address, in the language of the URL."""

    def test_unknown_address_returns_404_with_site_layout(self):
        r = self.client.get("/fa/no-such-page/")
        self.assertEqual(r.status_code, 404)
        self.assertTemplateUsed(r, "404.html")
        self.assertTemplateUsed(r, "base.html")       # header / footer of the site
        self.assertContains(r, 'content="noindex"', status_code=404)
        self.assertContains(r, 'href="/fa/"', status_code=404)   # "Back to Home"

    def test_page_is_translated(self):
        for lang, text in (("fa", "صفحه پیدا نشد"), ("en", "Page Not Found"), ("ar", "الصفحة غير موجودة")):
            r = self.client.get(f"/{lang}/no-such-page/")
            self.assertEqual(r.status_code, 404, lang)
            self.assertContains(r, text, status_code=404, msg_prefix=lang)

    def test_unknown_product_uses_the_same_page(self):
        r = self.client.get("/en/product/nope/")
        self.assertEqual(r.status_code, 404)
        self.assertTemplateUsed(r, "404.html")
