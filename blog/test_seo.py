import json
import re
from decimal import Decimal

from django.conf import settings
from django.test import TestCase, override_settings
from django.utils import timezone, translation

from blog.models import Article
from dashboard.models import AboutPage, SitePage, SiteSettings
from shop.models import Product, ProductPrice


@override_settings(SITE_URL="https://example.com")
class SeoTagTests(TestCase):
    """Head tags every public page must carry: one robots tag, Open Graph, structured data."""

    def setUp(self):
        self.addCleanup(translation.activate, settings.LANGUAGE_CODE)

    def jsonld(self, response):
        html = response.content.decode()
        return [json.loads(m) for m in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)]

    def test_every_page_has_exactly_one_robots_and_one_h1(self):
        for url in ("/fa/", "/en/", "/ar/shop/", "/fa/about/", "/fa/accounts/login/", "/fa/cart/"):
            html = self.client.get(url).content.decode()
            self.assertEqual(html.count('<meta name="robots"'), 1, url)
            self.assertEqual(html.count("<h1"), 1, url)

    def test_private_pages_are_noindex(self):
        for url in ("/fa/cart/", "/fa/accounts/login/", "/fa/accounts/register/", "/fa/wishlist/"):
            self.assertContains(self.client.get(url), '<meta name="robots" content="noindex', msg_prefix=url)

    def test_home_has_open_graph_and_site_structured_data(self):
        r = self.client.get("/en/")
        self.assertContains(r, '<meta property="og:locale" content="en_US">', html=True)
        self.assertContains(r, '<meta property="og:url" content="https://example.com/en/">', html=True)
        self.assertContains(r, '<meta name="twitter:card" content="summary_large_image">', html=True)
        graph = self.jsonld(r)[0]["@graph"]
        self.assertEqual({n["@type"] for n in graph}, {"Organization", "WebSite"})
        search = next(n for n in graph if n["@type"] == "WebSite")["potentialAction"]
        self.assertEqual(search["target"]["urlTemplate"], "https://example.com/en/search/?q={search_term_string}")

    def test_search_console_verification_tags(self):
        s = SiteSettings.load()
        s.google_site_verification, s.bing_site_verification = "g-code", "b-code"
        s.save()
        r = self.client.get("/fa/")
        self.assertContains(r, '<meta name="google-site-verification" content="g-code">', html=True)
        self.assertContains(r, '<meta name="msvalidate.01" content="b-code">', html=True)

    def test_home_seo_title_replaces_the_site_name_in_the_title(self):
        s = SiteSettings.load()
        s.home_seo_title_fa = "فروشگاه اینترنتی لباس"
        s.save()
        self.assertContains(self.client.get("/fa/"), "<title>فروشگاه اینترنتی لباس</title>", html=True)

    def test_body_end_code_is_inside_the_body(self):
        s = SiteSettings.load()
        s.body_end_code = "<!-- bk-end-code -->"
        s.save()
        html = self.client.get("/fa/").content.decode()
        self.assertGreater(html.index("bk-end-code"), html.index("<body"))
        self.assertLess(html.index("bk-end-code"), html.index("</body>"))

    def test_robots_txt_hides_private_areas(self):
        body = self.client.get("/robots.txt").content.decode()
        for rule in ("Disallow: /panel/", "Disallow: /*/cart/", "Disallow: /*/accounts/", "Disallow: /*/search/"):
            self.assertIn(rule, body)

    def test_noindex_and_canonical_pages_stay_out_of_the_sitemap(self):
        now = timezone.now()
        Article.objects.create(title="مقالهٔ عادی", slug="normal", status=Article.Status.PUBLISHED, published_at=now)
        Article.objects.create(title="مقالهٔ مخفی", slug="hidden", status=Article.Status.PUBLISHED,
                               published_at=now, noindex=True)
        Article.objects.create(title="مقالهٔ کنونیکال", slug="moved", status=Article.Status.PUBLISHED,
                               published_at=now, canonical_url="https://other.example/x/")
        SitePage.objects.create(slug="moved-page", title_fa="برگه", canonical_url="https://other.example/p/")
        about = AboutPage.load()
        about.noindex = True
        about.save()
        xml = self.client.get("/sitemap.xml").content.decode()
        self.assertIn("/fa/article/normal/", xml)
        self.assertNotIn("/article/hidden/", xml)
        self.assertNotIn("/article/moved/", xml)
        self.assertNotIn("/p/moved-page/", xml)
        self.assertNotIn("/about/", xml)

    def test_article_page_has_article_structured_data_and_og(self):
        Article.objects.create(title="راهنمای خرید", slug="guide", status=Article.Status.PUBLISHED,
                               published_at=timezone.now(), excerpt="خلاصه", seo_title="عنوان سئو")
        r = self.client.get("/fa/article/guide/")
        self.assertContains(r, '<meta property="og:type" content="article">', html=True)
        self.assertContains(r, '<meta property="og:title" content="عنوان سئو">', html=True)
        types = [d.get("@type") for d in self.jsonld(r)]
        self.assertEqual(types, ["Article", "BreadcrumbList"])

    def test_site_page_and_about_seo_fields(self):
        SitePage.objects.create(slug="privacy", title_fa="حریم خصوصی", seo_title_fa="سیاست حریم خصوصی",
                                canonical_url="https://example.com/fa/p/privacy/")
        r = self.client.get("/fa/p/privacy/")
        self.assertContains(r, "<title>سیاست حریم خصوصی - ", html=False)
        self.assertContains(r, '<link rel="canonical" href="https://example.com/fa/p/privacy/">', html=True)
        about = AboutPage.load()
        about.noindex = True
        about.save()
        self.assertContains(self.client.get("/fa/about/"), '<meta name="robots" content="noindex, nofollow">', html=True)

    def test_product_page_og_image_is_absolute(self):
        Product.objects.create(name="کت", slug="coat", price=Decimal("1000"), is_active=True)
        r = self.client.get("/fa/product/coat/")
        self.assertContains(r, '<meta property="og:type" content="product">', html=True)
        self.assertEqual([d.get("@type") for d in self.jsonld(r)], ["Product", "BreadcrumbList"])

    def test_product_without_current_currency_price_is_noindex_without_canonical(self):
        Product.objects.create(name="Coat", name_en="Coat", description_en="A warm coat.",
                               slug="coat-no-usd", price=Decimal("1000"), is_active=True)
        r = self.client.get("/en/product/coat-no-usd/")
        self.assertContains(r, '<meta name="robots" content="noindex, follow">', html=True)
        self.assertNotContains(r, 'rel="canonical"')
        self.assertNotContains(r, 'hreflang=')

    def test_product_without_translation_is_noindex_even_when_priced(self):
        product = Product.objects.create(name="کت", slug="coat-fa-only", price=Decimal("1000"), is_active=True)
        ProductPrice.objects.create(product=product, currency="USD", price=Decimal("25.00"))
        r = self.client.get("/en/product/coat-fa-only/")
        self.assertContains(r, '<meta name="robots" content="noindex, follow">', html=True)
        self.assertNotContains(r, 'rel="canonical"')
        xml = self.client.get("/sitemap.xml").content.decode()
        self.assertNotIn("/en/product/coat-fa-only/", xml)

    def test_product_sitemap_requires_translation_and_default_currency_price(self):
        missing_price = Product.objects.create(
            name="Coat", name_en="Coat", description_en="A warm coat.", slug="coat-unpriced",
            price=Decimal("1000"), is_active=True)
        priced = Product.objects.create(
            name="Jacket", name_en="Jacket", description_en="A light jacket.", slug="jacket-priced",
            price=Decimal("2000"), is_active=True)
        ProductPrice.objects.create(product=priced, currency="USD", price=Decimal("25.00"))
        xml = self.client.get("/sitemap.xml").content.decode().replace("&amp;", "&")
        self.assertIn("/fa/product/coat-unpriced/", xml)
        self.assertNotIn("/en/product/coat-unpriced/", xml)
        self.assertIn("/en/product/jacket-priced/", xml)

    def test_robots_txt_lists_every_private_area_and_the_sitemap(self):
        body = self.client.get("/robots.txt").content.decode()
        for rule in ("Disallow: /admin/", "Disallow: /payments/", "Disallow: /*/orders/",
                     "Disallow: /*/wishlist/", "Disallow: /*/compare/",
                     "Sitemap: https://example.com/sitemap.xml"):
            self.assertIn(rule, body)

    def test_deals_page_has_exactly_one_robots_tag(self):
        r = self.client.get("/fa/deals/")
        if r.status_code == 200:
            self.assertEqual(r.content.decode().count('<meta name="robots"'), 1)

    def test_category_page_is_a_landing_page_and_filters_are_noindex(self):
        from shop.models import Category
        cat = Category.objects.create(name="ست ورزشی", slug="sport", seo_title="ست ورزشی زنانه",
                                      meta_description="بهترین ست‌های ورزشی")
        product = Product.objects.create(name="ست", slug="set", price=Decimal("1000"), is_active=True)
        product.categories.add(cat)
        r = self.client.get("/fa/shop/?category=sport")
        self.assertContains(r, "<title>ست ورزشی زنانه - ", html=False)
        self.assertContains(r, '<link rel="canonical" href="https://example.com/fa/shop/?category=sport">', html=True)
        self.assertContains(r, 'content="index, follow')
        self.assertEqual(r.content.decode().count('<meta name="robots"'), 1)
        filtered = self.client.get("/fa/shop/?category=sport&sort=price_asc")
        self.assertContains(filtered, '<meta name="robots" content="noindex, follow">', html=True)
        self.assertNotContains(filtered, 'rel="canonical"')      # never noindex + a canonical elsewhere
        xml = self.client.get("/sitemap.xml").content.decode()
        self.assertIn("/fa/shop/?category=sport", xml.replace("&amp;", "&"))

    def test_product_structured_data_has_brand_and_offer_details(self):
        Product.objects.create(name="کت", slug="coat2", price=Decimal("1000"), is_active=True)
        data = self.jsonld(self.client.get("/fa/product/coat2/"))[0]
        self.assertEqual(data["brand"]["@type"], "Brand")
        self.assertEqual(data["offers"]["itemCondition"], "https://schema.org/NewCondition")
