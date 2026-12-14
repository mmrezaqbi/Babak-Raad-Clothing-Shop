"""
Canonical / noindex / hreflang rules of the list pages.

The rule behind every test: a page is either indexable and names *itself* as canonical, or it is "noindex"
and carries no canonical and no hreflang at all (the two signals must never contradict each other).
"""
import re
from decimal import Decimal
from html import unescape

from django.conf import settings
from django.test import TestCase, override_settings
from django.utils import timezone, translation

from blog.models import Article, ArticleCategory
from dashboard.models import AboutPage, SitePage
from deals.models import DealsPageSettings
from shop.models import Category, Product

ROOT = "https://example.com"


@override_settings(SITE_URL=ROOT, SHOP_FACET_CACHE_SECONDS=0)
class CanonicalTestCase(TestCase):
    def setUp(self):
        self.addCleanup(translation.activate, settings.LANGUAGE_CODE)

    def head(self, url):
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200, url)
        html = response.content.decode()

        def every(pattern):
            return [unescape(value) for value in re.findall(pattern, html)]

        return {
            "html": html,
            "robots": every(r'<meta name="robots" content="([^"]*)"'),
            "canonical": every(r'<link rel="canonical" href="([^"]*)"'),
            "hreflang": dict(re.findall(r'<link rel="alternate" hreflang="([^"]*)" href="([^"]*)"', html)),
            "og_url": every(r'<meta property="og:url" content="([^"]*)"'),
            "title": every(r"<title>(.*?)</title>"),
        }

    def assertIndexed(self, url, canonical, alternates=True):
        head = self.head(url)
        self.assertEqual(len(head["robots"]), 1, url)
        self.assertTrue(head["robots"][0].startswith("index"), f"{url}: {head['robots']}")
        self.assertEqual(head["canonical"], [ROOT + canonical], url)
        self.assertEqual(head["og_url"], [ROOT + canonical], url)
        if alternates:
            self.assertEqual(set(head["hreflang"]), {"fa", "en", "ar", "x-default"}, url)
        else:
            self.assertEqual(head["hreflang"], {}, url)
        return head

    def assertNotIndexed(self, url):
        head = self.head(url)
        self.assertEqual(len(head["robots"]), 1, url)
        self.assertTrue(head["robots"][0].startswith("noindex"), f"{url}: {head['robots']}")
        self.assertEqual(head["canonical"], [], url)
        self.assertEqual(head["hreflang"], {}, url)
        return head


class ShopCanonicalTests(CanonicalTestCase):
    def setUp(self):
        super().setUp()
        self.parent = Category.objects.create(name="ورزشی", slug="sport")
        self.child = Category.objects.create(name="ست", slug="sets", parent=self.parent)
        Category.objects.create(name="خالی", slug="empty")
        for number in range(14):                       # two pages of 12
            product = Product.objects.create(name=f"ست {number}", slug=f"set-{number}",
                                             price=Decimal("1000"), is_active=True)
            product.categories.add(self.child)

    def test_plain_shop_and_tracking_parameters(self):
        for url in ("/fa/shop/", "/fa/shop/?utm_source=x&gclid=1", "/fa/shop/?sort=newest", "/fa/shop/?page=1",
                    "/fa/shop/?price_min=abc", "/fa/shop/?page=abc"):
            self.assertIndexed(url, "/fa/shop/")

    def test_later_pages_are_canonical_to_themselves(self):
        head = self.assertIndexed("/fa/shop/?page=2", "/fa/shop/?page=2", alternates=False)
        self.assertNotEqual(head["title"], self.head("/fa/shop/")["title"])

    def test_page_past_the_end_points_at_the_last_page(self):
        self.assertIndexed("/fa/shop/?page=99", "/fa/shop/?page=2", alternates=False)

    def test_category_and_subcategory_are_landing_pages(self):
        for slug in ("sport", "sets"):
            self.assertIndexed(f"/fa/shop/?category={slug}", f"/fa/shop/?category={slug}")
            self.assertIndexed(f"/fa/shop/?page=2&category={slug}", f"/fa/shop/?category={slug}&page=2",
                               alternates=False)

    def test_category_breadcrumb_has_its_own_address(self):
        html = self.head("/fa/shop/?category=sets")["html"]
        self.assertIn(f'"item": "{ROOT}/fa/shop/?category=sets"', html)

    def test_every_language_names_itself_and_all_the_others(self):
        for lang in ("fa", "en", "ar"):
            head = self.head(f"/{lang}/shop/?category=sport")
            self.assertEqual(head["canonical"], [f"{ROOT}/{lang}/shop/?category=sport"])
            self.assertEqual(head["hreflang"], {
                **{code: f"{ROOT}/{code}/shop/?category=sport" for code in ("fa", "en", "ar")},
                "x-default": f"{ROOT}/fa/shop/?category=sport"})

    def test_sorted_filtered_and_price_addresses_are_noindex_without_canonical(self):
        for query in ("sort=price_asc", "sort=discount&category=sport", "price_min=100", "price_max=5000",
                      "color=999", "size=999", "fabric=x", "season=summer", "category=sport&category=sets",
                      "category=sport&price_min=1", "category=sport&sort=price_desc&page=2"):
            self.assertNotIndexed(f"/fa/shop/?{query}")

    def test_unknown_and_empty_categories_are_noindex(self):
        for slug in ("nothing", "empty"):
            self.assertNotIndexed(f"/fa/shop/?category={slug}")

    def test_category_hidden_by_an_inactive_parent_is_noindex(self):
        Category.objects.filter(pk=self.parent.pk).update(is_active=False)
        self.assertNotIndexed("/fa/shop/?category=sets")


class DealsCanonicalTests(CanonicalTestCase):
    def setUp(self):
        super().setUp()
        for number in range(30):
            Product.objects.create(name=f"کت {number}", slug=f"deal-{number}", price=Decimal("1000"),
                                   special_price=Decimal("800"), is_active=True)
        self.cfg = DealsPageSettings.load()
        self.cfg.per_page = 12
        self.cfg.save()

    def test_plain_and_later_pages(self):
        self.assertIndexed("/fa/deals/", "/fa/deals/")
        head = self.assertIndexed("/fa/deals/?page=2", "/fa/deals/?page=2", alternates=False)
        self.assertNotEqual(head["title"], self.head("/fa/deals/")["title"])

    def test_sorted_copy(self):
        other = "price_asc" if self.cfg.default_sort != "price_asc" else "price_desc"
        self.assertNotIndexed(f"/fa/deals/?sort={other}")

    def test_noindex_setting_drops_a_custom_canonical(self):
        self.cfg.noindex, self.cfg.canonical_url = True, "https://other.example/deals/"
        self.cfg.save()
        self.assertNotIndexed("/fa/deals/")

    def test_custom_canonical_has_no_hreflang(self):
        self.cfg.canonical_url = "https://other.example/deals/"
        self.cfg.save()
        head = self.head("/fa/deals/")
        self.assertEqual(head["canonical"], ["https://other.example/deals/"])
        self.assertEqual(head["hreflang"], {})


class ContentCanonicalTests(CanonicalTestCase):
    def setUp(self):
        super().setUp()
        news = ArticleCategory.objects.create(name="اخبار", slug="news")
        for number in range(12):                       # two pages of 9
            article = Article.objects.create(title=f"مقاله {number}", slug=f"a-{number}",
                                             status=Article.Status.PUBLISHED, published_at=timezone.now())
            article.categories.add(news)

    def test_article_list(self):
        self.assertIndexed("/fa/articles/", "/fa/articles/")
        head = self.assertIndexed("/fa/articles/?page=2", "/fa/articles/?page=2", alternates=False)
        self.assertNotEqual(head["title"], self.head("/fa/articles/")["title"])
        self.assertNotIndexed("/fa/articles/?category=news")
        self.assertNotIndexed("/fa/articles/?category=news&page=2")

    def test_noindex_content_has_no_canonical(self):
        Article.objects.create(title="مخفی", slug="hidden", status=Article.Status.PUBLISHED,
                               published_at=timezone.now(), noindex=True, canonical_url="https://other.example/x/")
        SitePage.objects.create(slug="hidden", title_fa="برگه", noindex=True,
                                canonical_url="https://other.example/p/")
        about = AboutPage.load()
        about.noindex = True
        about.save()
        for url in ("/fa/article/hidden/", "/fa/p/hidden/", "/fa/about/"):
            self.assertNotIndexed(url)
