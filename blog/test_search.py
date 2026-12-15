from datetime import timedelta
from decimal import Decimal
from django.urls import reverse
from django.conf import settings
from django.test import TestCase
from django.utils import timezone, translation

from blog.models import Article
from shop.models import Category, Product, ProductPrice


class SearchBase(TestCase):
    def setUp(self):
        self.addCleanup(translation.activate, settings.LANGUAGE_CODE)

    def suggest(self, q, lang="fa"):
        return self.client.get(f"/{lang}/search/suggest/", {"q": q}).json()

    def article(self, **kw):
        kw.setdefault("status", Article.Status.PUBLISHED)
        return Article.objects.create(**kw)


class SuggestTests(SearchBase):
    def test_product_comes_back_with_image_link_and_price(self):
        p = Product.objects.create(name="کیف چرمی", price=Decimal("1000000"),
                                   featured_image="products/featured/bag.jpg")
        data = self.suggest("کیف")
        self.assertEqual(len(data["products"]), 1)
        item = data["products"][0]
        self.assertEqual(item["title"], "کیف چرمی")
        self.assertEqual(item["url"], p.get_absolute_url())
        self.assertTrue(item["image"].endswith("products/featured/bag.jpg"))
        self.assertIn("1,000,000", item["price"])

    def test_article_comes_back_with_its_picture(self):
        a = self.article(title="راهنمای سایز", featured_image="blog/featured/size.jpg")
        item = self.suggest("سایز")["articles"][0]
        self.assertEqual(item["url"], reverse("article_detail", kwargs={"slug": a.slug}))
        self.assertTrue(item["image"].endswith("blog/featured/size.jpg"))
        self.assertEqual(item["url"], reverse("article_detail", kwargs={"slug": a.slug}))

    def test_too_short_query_returns_nothing(self):
        Product.objects.create(name="کیف", price=Decimal("10"))
        data = self.suggest("ک")
        self.assertEqual((data["products"], data["articles"]), ([], []))

    def test_hidden_content_is_never_offered(self):
        Product.objects.create(name="کیف مخفی", price=Decimal("10"), is_active=False)
        self.article(title="کیف پیش‌نویس", status=Article.Status.DRAFT)
        self.article(title="کیف آینده", published_at=timezone.now() + timedelta(days=3))
        data = self.suggest("کیف")
        self.assertEqual((data["products"], data["articles"]), ([], []))

    def test_arabic_letters_match_persian_text(self):
        Product.objects.create(name="کیف چرمی", price=Decimal("10"))
        self.assertEqual(len(self.suggest("كيف")["products"]), 1)

    def test_every_word_must_match(self):
        Product.objects.create(name="کیف چرمی", price=Decimal("10"))
        self.assertEqual(len(self.suggest("کیف چرمی")["products"]), 1)
        self.assertEqual(self.suggest("کیف پارچه‌ای")["products"], [])

    def test_translated_names_are_searched_and_shown_in_page_language(self):
        p = Product.objects.create(name="شال", name_en="Silk Shawl", price=Decimal("1000"))
        ProductPrice.objects.create(product=p, currency="USD", price=Decimal("10"))
        self.assertEqual(self.suggest("Silk", "en")["products"][0]["title"], "Silk Shawl")

    def test_product_without_a_price_in_the_visitors_currency_is_skipped(self):
        Product.objects.create(name="Plain Shawl", price=Decimal("1000"))
        self.assertEqual(self.suggest("Plain", "en")["products"], [])

    def test_category_name_matches(self):
        cat = Category.objects.create(name="مانتوی تابستانه")
        Product.objects.create(name="کتان", price=Decimal("10")).categories.add(cat)
        self.assertEqual(len(self.suggest("تابستانه")["products"]), 1)

    def test_post_is_not_allowed(self):
        self.assertEqual(self.client.post("/fa/search/suggest/", {"q": "کیف"}).status_code, 405)


class ResultsPageTests(SearchBase):
    def test_page_lists_products_and_articles_with_links(self):
        p = Product.objects.create(name="کیف چرمی", price=Decimal("1000000"))
        a = self.article(title="نگهداری کیف")
        r = self.client.get("/fa/search/", {"q": "کیف"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, p.get_absolute_url())
        self.assertContains(r, reverse("article_detail", kwargs={"slug": a.slug}))
        self.assertContains(r, "۱٬۰۰۰٬۰۰۰")        # Persian digits on /fa/
        self.assertContains(r, '<meta name="robots" content="noindex, follow">', html=True)
        self.assertContains(r, reverse("article_detail", kwargs={"slug": a.slug}))
        self.assertNotContains(r, "Lorem ipsum")

    def test_nothing_found_and_too_short_queries_get_a_message_not_an_error(self):
        self.assertEqual(self.client.get("/fa/search/", {"q": "چیزی نیست"}).status_code, 200)
        self.assertEqual(self.client.get("/fa/search/", {"q": "ک"}).status_code, 200)
        self.assertEqual(self.client.get("/fa/search/").status_code, 200)

    def test_type_tab_and_pagination(self):
        for i in range(13):
            Product.objects.create(name=f"کیف {i}", price=Decimal("10"))
        r = self.client.get("/fa/search/", {"q": "کیف", "type": "products"})
        self.assertEqual(len(r.context["product_items"]), 12)
        r2 = self.client.get("/fa/search/", {"q": "کیف", "type": "products", "page": 2})
        self.assertEqual(len(r2.context["product_items"]), 1)
        self.assertEqual(r.context["article_items"], [])

    def test_unknown_type_and_sort_fall_back_to_defaults(self):
        r = self.client.get("/fa/search/", {"q": "کیف", "type": "x", "sort": "y"})
        self.assertEqual((r.context["kind"], r.context["sort"]), ("all", "relevance"))

    def test_phrase_in_the_name_ranks_first(self):
        Product.objects.create(name="چرمی کیف", price=Decimal("10"))
        best = Product.objects.create(name="کیف چرمی", price=Decimal("10"))
        items = self.client.get("/fa/search/", {"q": "کیف چرمی"}).context["product_items"]
        self.assertEqual(items[0]["card"].product, best)


class HeaderAndArticlePageTests(SearchBase):
    def test_header_has_the_live_search_form_in_every_language(self):
        for lang in ("fa", "en", "ar"):
            r = self.client.get(f"/{lang}/")
            self.assertContains(r, "data-search-form", count=2)       # desktop + mobile
            self.assertContains(r, 'action="/%s/search/"' % lang, count=2)
            # with STATIC_MANIFEST the file name carries a content hash: search.<hash>.js
            self.assertRegex(r.content.decode(), r"js/search(\.[0-9a-f]+)?\.js")

    def test_article_page_shows_published_article_only(self):
        a = self.article(title="راهنمای سایز", content="<p>متن مقاله</p>")
        draft = self.article(title="پیش‌نویس", status=Article.Status.DRAFT)
        r = self.client.get(f"/fa/article/{a.slug}/")
        self.assertContains(r, "متن مقاله")
        self.assertEqual(self.client.get(f"/fa/article/{draft.slug}/").status_code, 404)
