from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from blog.models import Article
from dashboard.seo_analyzer import analyze, count_phrase, link_kind, words
from shop.models import Product

BODY = "<p>این ست ورزشی زنانه است.</p><h2>جنس پارچه</h2><p>" + "متن " * 320 + '<a href="/fa/shop/">فروشگاه</a></p>'


def checks(report, lang="fa"):
    return {(c["level"], c["label"]) for r in report if r["code"] == lang for c in r["checks"]}


class TextTests(TestCase):
    def test_persian_variants_and_half_space(self):
        self.assertEqual(words("سِت‌هاي ورزشي"), words("ست ورزشی"))
        self.assertEqual(count_phrase(words("دست ورزشی"), words("ست ورزشی")), 0)     # whole words only

    def test_link_kind(self):
        with self.settings(SITE_URL="https://example.com"):
            self.assertEqual(link_kind("/fa/shop/"), "internal")
            self.assertEqual(link_kind("https://www.example.com/x"), "internal")
            self.assertEqual(link_kind("https://other.com/"), "external")
            self.assertIsNone(link_kind("mailto:a@b.com"))
            self.assertIsNone(link_kind("#top"))


class AnalyzeTests(TestCase):
    def data(self, **kw):
        return {"title": "راهنمای خرید ست ورزشی زنانه برای تمرین", "content": BODY,
                "focus_keyword": "ست ورزشی", "seo_title": "", "meta_description": "", **kw}

    def test_good_article(self):
        found = checks(analyze("articles", Article(), self.data(), "x"))
        for label in ("کلیدواژه در H1", "کلیدواژه در پاراگراف اول", "طول محتوا", "ساختار تیترها"):
            self.assertIn(("good", label), found)

    def test_problems(self):
        body = '<h1>x</h1><h4>y</h4><p>کوتاه <img src="/a.jpg"></p>'
        found = checks(analyze("articles", Article(), self.data(content=body), "x"))
        for item in (("bad", "ساختار تیترها"), ("warn", "ساختار تیترها"), ("bad", "محتوای کوتاه"),
                     ("warn", "متن جایگزین تصاویر (Alt)"), ("warn", "لینک‌ها"), ("warn", "توضیحات متا")):
            self.assertIn(item, found)

    def test_duplicate_title_and_persian_fallback_on_english(self):
        Product.objects.create(name="ست دیگر", price=1, seo_title="عنوان یکسان")
        report = analyze("products", Product(), {"name": "الف", "name_en": "A set", "seo_title": "عنوان یکسان"}, "x")
        self.assertIn(("bad", "عنوان تکراری"), checks(report))
        self.assertIn(("bad", "عنوان سئو"), checks(report, "en"))
        self.assertEqual([c[0] for c in checks(report, "ar")], ["info"])

    def test_gallery_alt(self):
        data = {"name": "ست", "seo_gallery": "inl2", "inl2-TOTAL_FORMS": "3",
                "inl2-0-has_file:image": "1", "inl2-0-alt_text": "",
                "inl2-1-has_file:image": "1", "inl2-1-alt_text": "", "inl2-1-DELETE": "on"}
        report = analyze("products", Product(), data, "x")
        text = [c["text"] for c in report[0]["checks"] if "Alt" in c["label"]]
        self.assertEqual(text, ["1 تصویر از 1 تصویر Alt اختصاصی ندارد."])


class PanelViewTests(TestCase):
    def setUp(self):
        self.product = Product.objects.create(name="ست ورزشی", price=1)
        self.admin = get_user_model().objects.create_superuser("admin", "a@example.com", "pass-12345-word")

    def test_needs_staff(self):
        r = self.client.post(reverse("dashboard:seo", args=["products", self.product.pk]))
        self.assertEqual(r.status_code, 302)

    def test_analyses_unsaved_values_without_saving(self):
        self.client.force_login(self.admin)
        r = self.client.post(reverse("dashboard:seo", args=["products", self.product.pk]),
                             {"name": "ست ورزشی", "seo_title": "تازه", "description": "<script>x</script>"})
        self.assertContains(r, "seo-list")
        self.product.refresh_from_db()
        self.assertEqual(self.product.seo_title, "")

    def test_box_on_forms_and_unsupported_resource(self):
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse("dashboard:edit", args=["products", self.product.pk])), "seo-box")
        self.assertContains(self.client.get(reverse("dashboard:new", args=["articles"])), "seo-box")
        self.assertEqual(self.client.post("/panel/r/sources/new/seo/").status_code, 404)
