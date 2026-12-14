from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.test import TestCase, override_settings
from django.utils import timezone, translation

from blog.models import Article, ArticleImage
from orders.models import Order, OrderItem
from shop.models import Category, Color, Product, ProductPrice, ProductVariant, Size


@override_settings(SITE_URL="https://example.com")
class MultilingualTests(TestCase):
    def setUp(self):
        # Requests to /en/ or /ar/ leave that language active; don't leak it into later tests.
        self.addCleanup(translation.activate, settings.LANGUAGE_CODE)

    def test_robots_txt_points_to_the_sitemap(self):
        r = self.client.get("/robots.txt")
        self.assertContains(r, "Sitemap: https://example.com/sitemap.xml")

    def test_home_has_canonical_and_hreflang_for_every_language(self):
        for lang in ("fa", "en", "ar"):
            r = self.client.get(f"/{lang}/?utm_source=torob")
            self.assertContains(r, f'<link rel="canonical" href="https://example.com/{lang}/">', html=True)
            for other in ("fa", "en", "ar"):
                self.assertContains(
                    r, f'<link rel="alternate" hreflang="{other}" href="https://example.com/{other}/">', html=True)
            self.assertContains(
                r, '<link rel="alternate" hreflang="x-default" href="https://example.com/fa/">', html=True)

    def test_language_switcher_is_available_on_desktop_and_mobile(self):
        r = self.client.get("/en/")
        self.assertContains(r, 'action="/i18n/setlang/"', count=3)  # top bar, mobile, popup

    def test_switching_language_redirects_and_remembers_the_choice(self):
        r = self.client.post("/i18n/setlang/", {"language": "ar", "next": "/fa/cart/"})
        self.assertRedirects(r, "/ar/cart/", fetch_redirect_response=False)
        self.assertEqual(r.cookies["bk_lang"].value, "ar")

    def test_switching_works_when_browser_language_differs_from_the_page(self):
        r = self.client.post("/i18n/setlang/", {"language": "ar", "next": "/fa/cart/?x=1"},
                             headers={"Accept-Language": "en"})
        self.assertRedirects(r, "/ar/cart/?x=1", fetch_redirect_response=False)


class HomePageDataTests(TestCase):
    """The home page shows what is in the database, not demo content."""

    def setUp(self):
        self.addCleanup(translation.activate, settings.LANGUAGE_CODE)
        self.cat = Category.objects.create(name="مانتوی تابستانه")
        self.p1 = Product.objects.create(name="مانتو کتان", price=Decimal("1000000"))
        self.p1.categories.add(self.cat)

    def home(self, lang="fa"):
        return self.client.get(f"/{lang}/")

    def test_empty_shop_shows_no_product_sections_and_no_demo_content(self):
        Product.objects.all().delete()
        r = self.home()
        self.assertEqual(r.status_code, 200)
        for section in ("best-sellers", "promo-cards", "cards", "call-to-action"):
            self.assertNotContains(r, f'id="{section}"')
        self.assertNotContains(r, "Premium Wireless Headphones")

    def test_products_prices_and_categories_come_from_the_database(self):
        r = self.home()
        self.assertContains(r, "مانتو کتان")
        self.assertContains(r, "مانتوی تابستانه")
        self.assertContains(r, "۱٬۰۰۰٬۰۰۰")
        self.assertNotContains(r, "Premium Wireless Headphones")
        self.assertNotContains(r, "Lorem ipsum")

    def test_inactive_products_are_hidden(self):
        Product.objects.create(name="کالای مخفی", price=Decimal("5"), is_active=False)
        self.assertNotContains(self.home(), "کالای مخفی")

    def test_simple_product_can_be_added_to_the_cart_from_the_home_page(self):
        self.assertContains(self.home(), f'action="/fa/cart/add/{self.p1.pk}/"')

    def test_product_that_needs_a_size_has_no_one_click_add(self):
        self.p1.sizes.add(Size.objects.create(name="M"))
        self.assertNotContains(self.home(), f"/cart/add/{self.p1.pk}/")

    def test_sold_out_product_is_marked_unavailable(self):
        ProductVariant.objects.create(product=self.p1, size=Size.objects.create(name="S"),
                                      color=Color.objects.create(name="مشکی"), stock=0)
        r = self.home()
        self.assertNotContains(r, f"/cart/add/{self.p1.pk}/")
        self.assertFalse(r.context["best_sellers"][0].in_stock)

    def _order(self, product, quantity, status=Order.Status.PENDING):
        order = Order.objects.create(
            first_name="علی", last_name="رضایی", phone="09120000000", province="تهران",
            city="تهران", address="خیابان آزادی", status=status)
        OrderItem.objects.create(order=order, product=product, quantity=quantity)

    def test_best_sellers_are_ranked_by_units_sold_ignoring_cancelled_orders(self):
        p2 = Product.objects.create(name="شال", price=Decimal("200000"))
        p3 = Product.objects.create(name="روسری", price=Decimal("300000"))
        self._order(self.p1, 1)
        self._order(p2, 3)
        self._order(p3, 9, status=Order.Status.CANCELLED)   # does not count
        cards = self.home().context["best_sellers"]
        self.assertEqual([c.product for c in cards[:2]], [p2, self.p1])
        self.assertTrue(cards[0].ranked and cards[1].ranked)
        self.assertFalse(cards[2].ranked)                    # p3 is only a top-up
        self.assertEqual(self.home().context["hero_featured"].product, p2)

    def test_discounted_product_shows_sale_price_and_flash_sale_with_a_real_countdown(self):
        Product.objects.create(
            name="کیف", price=Decimal("1000000"), discount_percent=25,
            sale_ends_at=timezone.now() + timedelta(days=3))
        r = self.home()
        self.assertContains(r, "۷۵۰٬۰۰۰")
        self.assertContains(r, 'id="call-to-action"')
        self.assertContains(r, 'data-count="')
        self.assertEqual(r.context["flash_sale"]["max_percent"], 25)

    def test_no_active_sale_means_no_flash_sale_section(self):
        Product.objects.create(
            name="کیف", price=Decimal("1000000"), discount_percent=25,
            sale_ends_at=timezone.now() - timedelta(days=1))   # already over
        r = self.home()
        self.assertNotContains(r, 'id="call-to-action"')
        self.assertIsNone(r.context["flash_sale"])

    def test_prices_follow_the_visitors_currency(self):
        usd = Product.objects.create(name="شال", price=Decimal("1000"))
        ProductPrice.objects.create(product=usd, currency="USD", price=Decimal("12.99"))
        r = self.home("en")
        self.assertContains(r, "12.99\u00a0USD")      # the money filter never wraps a price
        self.assertNotContains(r, "مانتو کتان")          # has no USD price, so it is not offered

    def test_product_and_category_names_are_shown_in_the_page_language(self):
        self.cat.name_en, self.cat.name_ar = "Summer Coat", "معطف صيفي"
        self.cat.save()
        p = Product.objects.create(name="شال", name_en="Silk Shawl", name_ar="وشاح حرير", price=Decimal("1000"))
        p.categories.add(self.cat)
        ProductPrice.objects.create(product=p, currency="USD", price=Decimal("10"))
        ProductPrice.objects.create(product=p, currency="OMR", price=Decimal("4"))
        en, ar, fa = self.home("en"), self.home("ar"), self.home("fa")
        self.assertContains(en, "Silk Shawl")
        self.assertContains(en, "Summer Coat")
        self.assertContains(ar, "وشاح حرير")
        self.assertContains(ar, "معطف صيفي")
        self.assertNotContains(fa, "Silk Shawl")
        self.assertContains(fa, "مانتوی تابستانه")

    def test_missing_translation_shows_the_persian_name(self):
        p = Product.objects.create(name="شال بدون ترجمه", price=Decimal("1000"))
        ProductPrice.objects.create(product=p, currency="USD", price=Decimal("10"))
        self.assertContains(self.home("en"), "شال بدون ترجمه")

    def test_cart_count_in_the_hero_is_the_real_one(self):
        self.client.post(f"/fa/cart/add/{self.p1.pk}/", {"quantity": 2})
        self.assertContains(self.home(), '<span class="notification-dot">2</span>')


class ArticleLanguageImageTests(TestCase):
    def setUp(self):
        from django.utils import translation
        self.addCleanup(translation.activate, "fa")
        self.a = Article.objects.create(
            title="راهنمای سایز", featured_image="blog/featured/fa.jpg", featured_image_ar="blog/featured/ar/ar.jpg",
            featured_image_alt_ar="دليل المقاس")
        self.img = ArticleImage.objects.create(
            article=self.a, image="blog/content/fa.jpg", alt_text="جدول", caption="جدول سایز",
            image_en="blog/content/en/en.jpg", alt_text_en="Size chart", caption_en="Size chart")
        self.a.content = f"<p>متن</p>{self.img.placeholder}"
        self.a.save()

    def test_featured_image_per_language(self):
        from django.utils import translation
        with translation.override("ar"):
            self.assertEqual(self.a.localized_featured_image.name, "blog/featured/ar/ar.jpg")
            self.assertEqual(self.a.localized_featured_image_alt, "دليل المقاس")
        with translation.override("en"):                       # no English picture -> default
            self.assertEqual(self.a.localized_featured_image.name, "blog/featured/fa.jpg")
            self.assertEqual(self.a.localized_featured_image_alt, "راهنمای سایز")

    def test_inline_image_placeholder_renders_the_language_version(self):
        from django.utils import translation
        with translation.override("en"):
            html = str(Article.objects.get(pk=self.a.pk).content_html)
            self.assertIn("blog/content/en/en.jpg", html)
            self.assertIn("Size chart", html)
        with translation.override("fa"):
            html = str(Article.objects.get(pk=self.a.pk).content_html)
            self.assertIn("blog/content/fa.jpg", html)
            self.assertNotIn("en/en.jpg", html)


class ArticleTextTranslationTests(TestCase):
    def setUp(self):
        from django.utils import translation
        self.addCleanup(translation.activate, "fa")
        self.a = Article.objects.create(
            title="راهنمای سایز", title_en="Size guide", excerpt="خلاصه", content="<p>متن فارسی</p>",
            content_en="<p>English body</p>", seo_title_ar="دليل")

    def test_text_follows_language_with_persian_fallback(self):
        from django.utils import translation
        with translation.override("en"):
            self.assertEqual(self.a.localized_title, "Size guide")
            self.assertIn("English body", self.a.content_html)
            self.assertEqual(self.a.localized_excerpt, "خلاصه")       # not translated -> Persian
        with translation.override("ar"):
            self.assertEqual(self.a.localized_title, "راهنمای سایز")
            self.assertEqual(self.a.seo_title_or_title, "دليل")
            self.assertIn("متن فارسی", self.a.content_html)
        with translation.override("fa"):
            self.assertEqual(self.a.seo_title_or_title, "راهنمای سایز")
