from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import translation

from .currency import choose_currency
from .models import Category, Color, Product, ProductPrice, ProductVariant, Review, Size, rating_summary


class TranslationTests(TestCase):
    def setUp(self):
        self.addCleanup(translation.activate, "fa")
        self.p = Product.objects.create(
            name="شال", price=Decimal("1000"), name_en="Silk Shawl",
            description="<p>توضیح فارسی</p>", description_en="<p>English text</p>",
            seo_title="عنوان سئو", meta_description="توضیح متا")
        self.c = Category.objects.create(name="زنانه", name_ar="نسائي", description="فارسی")

    def test_text_follows_the_active_language(self):
        with translation.override("en"):
            self.assertEqual(self.p.localized_name, "Silk Shawl")
            self.assertIn("English text", self.p.description_html)
        with translation.override("fa"):
            self.assertEqual(self.p.localized_name, "شال")
            self.assertIn("توضیح فارسی", self.p.description_html)

    def test_empty_translation_falls_back_to_persian(self):
        with translation.override("ar"):
            self.assertEqual(self.p.localized_name, "شال")        # no Arabic name yet
            self.assertEqual(self.p.seo_title_or_name, "عنوان سئو")
            self.assertEqual(self.p.meta_description_or_excerpt, "توضیح متا")
            self.assertEqual(self.c.localized_name, "نسائي")      # translated
            self.assertEqual(self.c.localized_description, "فارسی")  # not translated
        with translation.override("en"):
            self.assertEqual(self.c.localized_name, "زنانه")

    def test_seo_title_falls_back_to_the_translated_name(self):
        p = Product.objects.create(name="کیف", name_en="Bag", price=Decimal("1"))
        with translation.override("en"):
            self.assertEqual(p.seo_title_or_name, "Bag")


class VariantTests(TestCase):
    def setUp(self):
        self.s, self.m = Size.objects.create(name="S", order=1), Size.objects.create(name="M", order=2)
        self.black, self.white = Color.objects.create(name="مشکی"), Color.objects.create(name="سفید")
        self.p = Product.objects.create(name="مانتو", price=Decimal("1000"))

    def test_black_s_and_black_m_have_separate_stock(self):
        ProductVariant.objects.create(product=self.p, color=self.black, size=self.s, stock=5)
        ProductVariant.objects.create(product=self.p, color=self.black, size=self.m, stock=2)
        self.assertEqual(ProductVariant.objects.get(color=self.black, size=self.s).stock, 5)
        self.assertEqual(ProductVariant.objects.get(color=self.black, size=self.m).stock, 2)
        self.assertEqual(self.p.total_stock, 7)
        self.assertTrue(self.p.in_stock)

    def test_duplicate_combination_is_rejected_everywhere(self):
        ProductVariant.objects.create(product=self.p, color=self.black, size=self.s, stock=1)
        dup = ProductVariant(product=self.p, color=self.black, size=self.s, stock=3)
        with self.assertRaises(ValidationError):
            dup.full_clean()
        with self.assertRaises(IntegrityError), transaction.atomic():
            ProductVariant.objects.create(product=self.p, color=self.black, size=self.s, stock=3)
        # NULL-based combinations are protected too (size only / plain)
        ProductVariant.objects.create(product=self.p, size=self.m, stock=1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            ProductVariant.objects.create(product=self.p, size=self.m, stock=1)

    def test_product_options_follow_variants(self):
        v1 = ProductVariant.objects.create(product=self.p, color=self.black, size=self.s, stock=1)
        ProductVariant.objects.create(product=self.p, color=self.white, size=self.m, stock=1)
        self.assertEqual({x.name for x in self.p.sizes.all()}, {"S", "M"})
        self.assertEqual({x.name for x in self.p.colors.all()}, {"مشکی", "سفید"})
        v1.delete()
        self.assertEqual({x.name for x in self.p.sizes.all()}, {"M"})

    def test_generate_variants_creates_missing_combinations_only(self):
        self.p.sizes.add(self.s, self.m); self.p.colors.add(self.black)
        self.assertEqual(self.p.generate_variants(), 2)
        ProductVariant.objects.filter(size=self.s).update(stock=9)
        self.assertEqual(self.p.generate_variants(), 0)  # nothing new, stock untouched
        self.assertEqual(ProductVariant.objects.get(size=self.s).stock, 9)
        self.assertEqual(Product.objects.create(name="x", price=1).generate_variants(), 0)

    def test_auto_variants_follow_the_ticked_sizes_and_colors(self):
        from .models import auto_variants
        r = auto_variants(self.p, [self.s, self.m], [self.black, self.white])
        self.assertEqual(r["created"], 4)
        self.assertEqual(self.p.variants.count(), 4)
        ProductVariant.objects.filter(size=self.m, color=self.black).update(stock=5)
        # M un-ticked: its empty combination goes, the one with stock stays (and is reported)
        r = auto_variants(self.p, [self.s], [self.black, self.white], old_sizes=[self.s, self.m], old_colors=[self.black, self.white])
        self.assertEqual((r["created"], r["deleted"], r["kept"]), (0, 1, 1))
        self.assertTrue(ProductVariant.objects.filter(size=self.m, color=self.black, stock=5).exists())
        self.assertFalse(ProductVariant.objects.filter(size=self.m, color=self.white).exists())

    def test_stock_not_tracked_without_variants_and_inactive_variants_do_not_count(self):
        self.assertIsNone(self.p.total_stock)
        self.assertTrue(self.p.in_stock)
        ProductVariant.objects.create(product=self.p, color=self.black, size=self.s, stock=4, is_active=False)
        self.assertEqual(self.p.total_stock, 0)
        self.assertFalse(self.p.in_stock)

    def test_variants_data_for_templates(self):
        ProductVariant.objects.create(product=self.p, color=self.black, size=self.s, stock=3)
        self.assertEqual(self.p.variants_data, [{"size": self.s.pk, "color": self.black.pk, "stock": 3}])

    def test_admin_product_page_with_inline_and_generate_action(self):
        get_user_model().objects.create_superuser("admin", "a@a.com", "pw")
        self.client.login(username="admin", password="pw")
        self.assertEqual(self.client.get(f"/admin/shop/product/{self.p.pk}/change/").status_code, 200)
        self.p.sizes.add(self.s); self.p.colors.add(self.black)
        r = self.client.post("/admin/shop/product/", {"action": "generate_variants", "_selected_action": [self.p.pk]})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.p.variants.count(), 1)


class CurrencyTests(TestCase):
    def setUp(self):
        self.p = Product.objects.create(name="شال", price=Decimal("1000000"), discount_percent=15)

    def test_each_language_offers_its_own_currencies(self):
        self.assertEqual(choose_currency("fa"), "IRT")
        self.assertEqual(choose_currency("en", "KWD"), "USD")
        self.assertEqual(choose_currency("ar"), "OMR")
        self.assertEqual(choose_currency("ar", "IQD"), "IQD")

    def test_toman_price_comes_from_the_product(self):
        self.assertEqual(self.p.price_in("IRT"), (Decimal("1000000"), Decimal("850000")))

    def test_missing_currency_price_is_none(self):
        self.assertIsNone(self.p.price_in("USD"))

    def test_discount_is_rounded_to_the_currency(self):
        ProductPrice.objects.create(product=self.p, currency="KWD", price=Decimal("3.999"))
        ProductPrice.objects.create(product=self.p, currency="USD", price=Decimal("12.99"))
        self.assertEqual(self.p.price_in("KWD")[1], Decimal("3.399"))
        self.assertEqual(self.p.price_in("USD")[1], Decimal("11.04"))

    def test_special_price_wins_over_percent(self):
        ProductPrice.objects.create(product=self.p, currency="OMR", price=Decimal("5"), special_price=Decimal("4"))
        self.assertEqual(self.p.price_in("OMR"), (Decimal("5"), Decimal("4")))

    def test_too_many_decimals_and_duplicates_are_rejected(self):
        with self.assertRaises(ValidationError):
            ProductPrice(product=self.p, currency="USD", price=Decimal("1.999")).full_clean()
        ProductPrice.objects.create(product=self.p, currency="USD", price=Decimal("1"))
        with self.assertRaises(IntegrityError), transaction.atomic():
            ProductPrice.objects.create(product=self.p, currency="USD", price=Decimal("2"))


class LanguageImageTests(TestCase):
    """Each language has its own gallery: Persian shows Persian pictures, English English, Arabic Arabic."""

    def setUp(self):
        from .models import ProductImage
        self.addCleanup(translation.activate, "fa")
        self.p = Product.objects.create(
            name="شال", name_en="Shawl", name_ar="وشاح", price=Decimal("1000"),
            featured_image="products/featured/fa.jpg", featured_image_en="products/featured/en/en.jpg")
        ProductImage.objects.create(product=self.p, image="products/gallery/fa1.jpg", alt_text="شال ابریشم")
        ProductImage.objects.create(product=self.p, image_en="products/gallery/en/en1.jpg", alt_text_en="Silk shawl")
        ProductImage.objects.create(product=self.p, image_en="products/gallery/en/en2.jpg")
        ProductImage.objects.create(product=self.p, image_ar="products/gallery/ar/ar1.jpg", alt_text_ar="وشاح حرير")

    def names(self, lang):
        p = Product.objects.prefetch_related("gallery").get(pk=self.p.pk)
        with translation.override(lang):
            return [f.name for f, _alt in p.gallery_images()]

    def test_every_language_shows_only_its_own_pictures(self):
        self.assertEqual(self.names("fa"), ["products/featured/fa.jpg", "products/gallery/fa1.jpg"])
        self.assertEqual(self.names("en"), ["products/featured/en/en.jpg", "products/gallery/en/en1.jpg",
                                            "products/gallery/en/en2.jpg"])
        self.assertEqual(self.names("ar"), ["products/gallery/ar/ar1.jpg"])      # no Arabic featured image

    def test_alt_text_follows_the_picture_language(self):
        p = Product.objects.prefetch_related("gallery").get(pk=self.p.pk)
        with translation.override("en"):
            self.assertEqual([a for _f, a in p.gallery_images()], ["Shawl", "Silk shawl", "Shawl"])
        with translation.override("ar"):
            self.assertEqual([a for _f, a in p.gallery_images()], ["وشاح حرير"])

    def test_language_without_any_picture_falls_back_to_persian(self):
        from .models import ProductImage
        p = Product.objects.create(name="کیف", price=Decimal("1"))
        ProductImage.objects.create(product=p, image="products/gallery/bag.jpg")
        with translation.override("ar"):
            self.assertEqual(p.display_image.name, "products/gallery/bag.jpg")
        ProductImage.objects.create(product=p, image_ar="products/gallery/ar/bag.jpg")
        with translation.override("ar"):                       # now Arabic has its own: Persian is no longer mixed in
            self.assertEqual([f.name for f, _a in p.gallery_images()], ["products/gallery/ar/bag.jpg"])
        with translation.override("fa"):
            self.assertEqual([f.name for f, _a in p.gallery_images()], ["products/gallery/bag.jpg"])

    def test_display_image_is_the_first_picture_of_the_language(self):
        self.assertIsNone(Product.objects.create(name="کیف", price=Decimal("1")).display_image)
        with translation.override("en"):
            self.assertEqual(self.p.display_image.name, "products/featured/en/en.jpg")
        with translation.override("ar"):
            self.assertEqual(self.p.display_image.name, "products/gallery/ar/ar1.jpg")

    def test_a_gallery_row_needs_at_least_one_picture(self):
        from django.core.exceptions import ValidationError
        from .models import ProductImage
        with self.assertRaises(ValidationError):
            ProductImage(product=self.p).full_clean()
        ProductImage(product=self.p, image_ar="products/gallery/ar/x.jpg").full_clean()   # Arabic-only row is fine

    def test_product_page_gallery_per_language(self):
        expected = {
            "fa": ["fa.jpg", "fa1.jpg"],
            "en": ["en.jpg", "en1.jpg", "en2.jpg"],
            "ar": ["ar1.jpg"],
        }
        for lang, files in expected.items():
            r = self.client.get(f"/{lang}/product/{self.p.slug}/")
            self.assertEqual(r.status_code, 200, lang)
            self.assertEqual([g["url"].rsplit("/", 1)[-1] for g in r.context["gallery"]], files, lang)


class ProductPageTests(TestCase):
    """The product page reads everything from the database and every product is linked to it."""

    def setUp(self):
        from django.conf import settings
        self.addCleanup(translation.activate, settings.LANGUAGE_CODE)
        self.cat = Category.objects.create(name="زنانه", name_en="Women")
        self.s, self.m = Size.objects.create(name="S", order=1), Size.objects.create(name="M", order=2)
        self.black = Color.objects.create(name="مشکی", hex_code="#000000")
        self.p = Product.objects.create(
            name="ست ورزشی", name_en="Sport Set", price=Decimal("1000"), special_price=Decimal("800"),
            description="<p>توضیح <b>فارسی</b></p>", description_en="<p>English text</p>",
            fabric="پنبه", piece_count=2, featured_image="products/featured/fa.jpg",
            featured_image_en="products/featured/en/en.jpg")
        self.p.categories.add(self.cat)
        ProductVariant.objects.create(product=self.p, size=self.s, color=self.black, stock=3)
        ProductVariant.objects.create(product=self.p, size=self.m, color=self.black, stock=0)
        ProductPrice.objects.create(product=self.p, currency="USD", price=Decimal("20"))

    def url(self, lang="fa"):
        with translation.override(lang):
            return self.p.get_absolute_url()

    def test_url_is_per_language_and_uses_the_unicode_slug(self):
        self.assertTrue(self.url("fa").startswith("/fa/product/"))
        self.assertTrue(self.url("en").startswith("/en/product/"))
        self.assertEqual(self.client.get(self.url("fa")).status_code, 200)

    def test_page_shows_database_content_in_persian(self):
        r = self.client.get(self.url("fa"))
        self.assertContains(r, "ست ورزشی")
        self.assertContains(r, "<b>فارسی</b>", html=False)          # description is trusted HTML
        self.assertContains(r, "پنبه")
        self.assertContains(r, "products/featured/fa.jpg")
        self.assertContains(r, "800")                                 # price to pay (special price)
        self.assertContains(r, f'action="/fa/cart/add/{self.p.pk}/"')

    def test_page_follows_language_text_image_and_currency(self):
        r = self.client.get(self.url("en"))
        self.assertContains(r, "Sport Set")
        self.assertContains(r, "English text")
        self.assertContains(r, "products/featured/en/en.jpg")
        self.assertNotContains(r, "products/featured/fa.jpg")
        self.assertContains(r, "USD")

    def test_not_priced_in_currency_cannot_be_bought(self):
        ProductPrice.objects.filter(product=self.p).delete()
        r = self.client.get(self.url("en"))
        self.assertContains(r, "Not priced in this currency.")
        self.assertContains(r, 'id="add-btn" disabled')

    def test_stock_data_for_the_variant_picker(self):
        r = self.client.get(self.url("fa"))
        data = r.context["stock_data"]
        self.assertTrue(data["tracked"])
        self.assertEqual(sorted(v["stock"] for v in data["variants"]), [0, 3])
        self.assertContains(r, 'class="btn-check" name="size"', count=1)    # only S: M is sold out, so it is not offered
        self.assertNotContains(r, f'id="size-{self.m.pk}"')
        self.assertContains(r, 'class="btn-check" name="color"', count=1)

    def test_inactive_or_unknown_products_are_404(self):
        self.assertEqual(self.client.get("/fa/product/nope/").status_code, 404)
        self.p.is_active = False
        self.p.save()
        self.assertEqual(self.client.get(self.url("fa")).status_code, 404)

    def test_seo_head(self):
        r = self.client.get(self.url("fa"))
        self.assertContains(r, 'rel="canonical"')
        self.assertContains(r, 'hreflang="en"')
        self.assertContains(r, '"@type": "Product"')
        self.assertContains(r, '"priceCurrency": "IRR"')             # Toman is sent as Rial (x10)
        self.assertContains(r, '"price": "8000.00"')

    def test_size_chart_and_related_products(self):
        from .models import SizeChartRow
        SizeChartRow.objects.create(product=self.p, size="S", chest="90", waist="")
        other = Product.objects.create(name="شلوار", price=Decimal("500"))
        other.categories.add(self.cat)
        r = self.client.get(self.url("fa"))
        with translation.override("fa"):                             # the page is rendered in Persian
            expected = [translation.gettext("Chest")]
        self.assertEqual(r.context["size_charts"][0]["columns"], expected)   # only columns that have data
        self.assertEqual([c.product for c in r.context["related"]], [other])
        self.assertContains(r, other.get_absolute_url())

    def test_add_to_cart_from_the_page_form(self):
        r = self.client.post(f"/fa/cart/add/{self.p.pk}/",
                             {"size": self.s.pk, "color": self.black.pk, "quantity": 2, "next": self.url("fa")})
        self.assertRedirects(r, self.url("fa"))
        r = self.client.get("/fa/cart/")
        self.assertContains(r, self.url("fa"))                       # cart line links back to the product

    def test_home_cart_and_sitemap_link_to_the_product(self):
        self.client.post(f"/fa/cart/add/{self.p.pk}/", {"size": self.s.pk, "color": self.black.pk})
        self.assertContains(self.client.get("/fa/"), self.url("fa"))
        self.assertContains(self.client.get("/fa/cart/"), self.url("fa"))
        sitemap = self.client.get("/sitemap.xml").content.decode()
        self.assertIn("/product/", sitemap)
        self.assertIn("/en/product/", sitemap)                       # one URL per language


class SizeColorTranslationTests(TestCase):
    def test_localized_name_uses_translation_and_falls_back_to_persian(self):
        color = Color.objects.create(name="سبز", name_en="Green")
        size = Size.objects.create(name="فری", name_en="Free size", name_ar="مقاس واحد")
        with translation.override("en"):
            self.assertEqual(color.localized_name, "Green")
            self.assertEqual(size.localized_name, "Free size")
        with translation.override("ar"):
            self.assertEqual(color.localized_name, "سبز")      # no Arabic name -> Persian
            self.assertEqual(size.localized_name, "مقاس واحد")
        with translation.override("fa"):
            self.assertEqual(color.localized_name, "سبز")


class ProductSpecificationsTests(TestCase):
    """Zipper, trims, cuff, stretch, fits, usage, weight and year are shown in the active language."""

    def setUp(self):
        from django.conf import settings
        self.addCleanup(translation.activate, settings.LANGUAGE_CODE)
        self.p = Product.objects.create(
            name="ست ورزشی", price=Decimal("1000"), fabric="پنبه", piece_count=2,
            zipper_type="فلزی", zipper_type_en="Metal", hardware_type="دکمه فشاری",
            cuff_type="کش‌دار", fabric_stretch="medium", top_fit="regular", bottom_fit="slim",
            usage="روزمره، دورهمی", usage_en="Daily, Party", package_weight_g=1500, production_year=1405,
            country_of_origin="ترکیه", country_of_origin_en="Turkey")

    def test_rows_in_persian(self):
        with translation.override("fa"):
            rows = dict(self.p.spec_rows)
        self.assertEqual(rows["جنس زیپ"], "فلزی")
        self.assertEqual(rows["میزان کشسانی پارچه"], "کشسانی متوسط")
        self.assertEqual(rows["نوع تن‌خور پایین‌تنه"], "اسلیم")
        self.assertEqual(rows["استفاده برای"], "روزمره، دورهمی")
        self.assertEqual(rows["وزن کامل بسته"], "1.5 کیلوگرم")
        self.assertEqual(rows["سال تولید"], "1405")
        self.assertEqual(rows["کشور تولید کننده"], "ترکیه")

    def test_rows_in_english_fall_back_to_persian_text(self):
        with translation.override("en"):
            rows = dict(self.p.spec_rows)
        self.assertEqual(rows["Zipper material"], "Metal")
        self.assertEqual(rows["Trims & hardware"], "دکمه فشاری")      # no English text yet
        self.assertEqual(rows["Fabric stretch"], "Medium stretch")
        self.assertEqual(rows["Suitable for"], "Daily, Party")
        self.assertEqual(rows["Package weight"], "1.5 kg")
        self.assertEqual(rows["Country of manufacture"], "Turkey")

    def test_empty_specs_are_hidden(self):
        bare = Product.objects.create(name="ساده", price=Decimal("10"))
        self.assertEqual(bare.spec_rows, [])

    def test_small_weight_is_in_grams(self):
        self.p.package_weight_g = 750
        with translation.override("en"):
            self.assertEqual(self.p.localized_package_weight, "750 g")

    def test_product_page_and_compare_show_the_specs(self):
        with translation.override("fa"):
            url = self.p.get_absolute_url()
        self.assertContains(self.client.get(url), "جنس زیپ")
        from django.urls import reverse
        with translation.override("fa"):
            self.client.post(reverse("wishlist:compare_toggle", args=[self.p.pk]))
            r = self.client.get(reverse("wishlist:compare"))
        self.assertContains(r, "نوع سر آستین")
        self.assertContains(r, "کشسانی متوسط")


class ReviewTests(TestCase):
    """Reviews: who may post is a site setting, every review waits for approval in the panel."""

    def setUp(self):
        from django.conf import settings
        from django.contrib.auth import get_user_model
        from dashboard.models import SiteSettings
        self.addCleanup(translation.activate, settings.LANGUAGE_CODE)
        self.site = SiteSettings.load()
        self.p = Product.objects.create(name="ست ورزشی", price=Decimal("1000"))
        self.user = get_user_model().objects.create_user("ali", "ali@example.com", "pw12345678")
        with translation.override("fa"):
            self.url = self.p.get_absolute_url()

    def set_login_required(self, value):
        self.site.reviews_login_required = value
        self.site.save()

    def post(self, **extra):
        data = {"rating": "5", "body": "پارچه عالی و دوخت تمیز", "name": "مهمان", **extra}
        return self.client.post(self.url, data)

    def test_default_requires_login(self):
        self.assertTrue(self.site.reviews_login_required)

    def test_guest_cannot_post_when_login_is_required(self):
        r = self.post()
        self.assertEqual(r.status_code, 302)
        self.assertIn("/login/", r["Location"])
        self.assertEqual(Review.objects.count(), 0)
        self.assertNotContains(self.client.get(self.url), 'name="rating"')

    def test_guest_can_post_when_allowed_and_review_waits_for_approval(self):
        self.set_login_required(False)
        self.assertContains(self.client.get(self.url), 'name="rating"')
        r = self.post()
        self.assertEqual(r.status_code, 302)
        review = Review.objects.get()
        self.assertEqual((review.name, review.rating, review.status, review.user), ("مهمان", 5, "pending", None))
        page = self.client.get(self.url)
        self.assertNotContains(page, "پارچه عالی")            # not public yet
        self.assertEqual(page.context["rating"]["count"], 0)
        review.status = "approved"
        review.save()
        page = self.client.get(self.url)
        self.assertContains(page, "پارچه عالی")
        self.assertEqual(page.context["rating"]["count"], 1)

    def test_guest_needs_a_name_and_a_valid_rating(self):
        self.set_login_required(False)
        self.assertEqual(self.post(name="").status_code, 200)
        self.assertEqual(self.post(rating="9").status_code, 200)
        self.assertEqual(self.post(body="x").status_code, 200)
        self.assertEqual(Review.objects.count(), 0)

    def test_honeypot_creates_nothing(self):
        self.set_login_required(False)
        self.post(website="http://spam.example")
        self.assertEqual(Review.objects.count(), 0)

    def test_guest_can_review_a_product_only_once_per_session(self):
        self.set_login_required(False)
        self.post()
        self.post()
        self.assertEqual(Review.objects.count(), 1)

    def test_logged_in_user_posts_with_account_name_and_only_once(self):
        self.client.force_login(self.user)
        self.post(name="")
        self.post()
        review = Review.objects.get()
        self.assertEqual((review.user, review.name, review.email), (self.user, "ali", "ali@example.com"))

    def test_rating_summary_counts_only_approved(self):
        for rating, status in ((5, "approved"), (4, "approved"), (1, "pending"), (2, "rejected")):
            Review.objects.create(product=self.p, name="x", rating=rating, body="متن نظر", status=status)
        summary = rating_summary(self.p)
        self.assertEqual((summary["count"], summary["average"]), (2, Decimal("4.5")))
        self.assertEqual(summary["bars"][0], (5, 1, 50))

    def test_json_ld_has_the_aggregate_rating(self):
        Review.objects.create(product=self.p, name="x", rating=4, body="متن نظر", status="approved")
        self.assertContains(self.client.get(self.url), "aggregateRating")


class ReviewPanelTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        self.staff = get_user_model().objects.create_superuser("boss", "b@example.com", "pw12345678")
        self.client.force_login(self.staff)
        self.p = Product.objects.create(name="ست", price=Decimal("1"))
        self.r = Review.objects.create(product=self.p, name="مهمان", rating=3, body="متن نظر")

    def test_list_and_quick_approve_and_reject(self):
        from django.urls import reverse
        self.assertContains(self.client.get(reverse("dashboard:list", args=["reviews"])), "مهمان")
        self.client.post(reverse("dashboard:quick", args=["reviews", self.r.pk, "status", "approved"]))
        self.r.refresh_from_db()
        self.assertEqual(self.r.status, "approved")
        self.client.post(reverse("dashboard:quick", args=["reviews", self.r.pk, "status", "rejected"]))
        self.r.refresh_from_db()
        self.assertEqual(self.r.status, "rejected")

    def test_quick_rejects_unknown_values_and_get(self):
        from django.urls import reverse
        url = reverse("dashboard:quick", args=["reviews", self.r.pk, "status", "bogus"])
        self.assertEqual(self.client.post(url).status_code, 404)
        ok = reverse("dashboard:quick", args=["reviews", self.r.pk, "status", "approved"])
        self.assertEqual(self.client.get(ok).status_code, 405)

    def test_edit_page_and_site_setting_are_in_the_panel(self):
        from django.urls import reverse
        self.assertEqual(self.client.get(reverse("dashboard:edit", args=["reviews", self.r.pk])).status_code, 200)
        from dashboard.models import SiteSettings
        r = self.client.get(reverse("dashboard:edit", args=["settings", SiteSettings.load().pk]))
        self.assertContains(r, "reviews_login_required")
        self.assertContains(self.client.get(reverse("dashboard:home")), "نظر در انتظار تایید")

class ShopPageTests(TestCase):
    """/shop/: filters by category, colour, size, fabric, season and price, plus sorting and paging."""

    @classmethod
    def setUpTestData(cls):
        cls.women = Category.objects.create(name="زنانه")
        cls.sport = Category.objects.create(name="ست ورزشی", parent=cls.women)
        cls.men = Category.objects.create(name="مردانه")
        cls.s, cls.m = Size.objects.create(name="S", order=1), Size.objects.create(name="M", order=2)
        cls.black = Color.objects.create(name="مشکی", hex_code="#000000")
        cls.olive = Color.objects.create(name="زیتونی", hex_code="#6B8E23")

        def make(name, price, categories, season="", fabric="", variants=(), **extra):
            p = Product.objects.create(name=name, price=Decimal(price), season=season, fabric=fabric, **extra)
            p.categories.set(categories)
            for size, color, stock in variants:
                ProductVariant.objects.create(product=p, size=size, color=color, stock=stock)
            return p

        cls.set_ = make("ست ورزشی زنانه", "1000000", [cls.sport], season="summer", fabric="پنبه",
                        variants=[(cls.s, cls.black, 3), (cls.m, cls.olive, 0)])
        cls.coat = make("پالتو مردانه", "3000000", [cls.men], season="winter", fabric="پشم",
                        variants=[(cls.m, cls.black, 5)])
        cls.tee = make("تیشرت", "500000", [cls.men], season="all", fabric="پنبه")          # no variants: stock not tracked
        cls.sale = make("شلوار", "2000000", [cls.women], season="autumn", fabric="جین", discount_percent=50,
                        variants=[(cls.s, cls.olive, 2)])
        cls.hidden = make("غیرفعال", "100", [cls.women], is_active=False)

    def names(self, query=""):
        with translation.override("fa"):
            response = self.client.get(reverse("shop:list") + query)
        self.assertEqual(response.status_code, 200)
        return {c.product.name for item in response.context["items"] for c in [item["card"]]}, response

    def test_lists_active_products_only(self):
        names, response = self.names()
        self.assertEqual(names, {"ست ورزشی زنانه", "پالتو مردانه", "تیشرت", "شلوار"})
        self.assertEqual(response.context["total"], 4)

    def test_category_includes_subcategories(self):
        names, _ = self.names(f"?category={self.women.slug}")
        self.assertEqual(names, {"ست ورزشی زنانه", "شلوار"})
        names, _ = self.names(f"?category={self.sport.slug}")
        self.assertEqual(names, {"ست ورزشی زنانه"})

    def test_color_and_size_use_stock_of_the_same_variant(self):
        self.assertEqual(self.names(f"?color={self.black.pk}")[0], {"ست ورزشی زنانه", "پالتو مردانه"})
        # M is in stock only for the coat (the sport set's M variant has no stock)
        self.assertEqual(self.names(f"?size={self.m.pk}")[0], {"پالتو مردانه"})
        # sport set: S exists in black, M exists in olive but is sold out -> M + olive matches nothing
        self.assertEqual(self.names(f"?size={self.m.pk}&color={self.olive.pk}")[0], set())
        self.assertEqual(self.names(f"?size={self.s.pk}&color={self.black.pk}")[0], {"ست ورزشی زنانه"})

    def test_several_values_of_one_filter_are_or(self):
        names, _ = self.names(f"?color={self.black.pk}&color={self.olive.pk}")
        self.assertEqual(names, {"ست ورزشی زنانه", "پالتو مردانه", "شلوار"})

    def test_fabric(self):
        self.assertEqual(self.names("?fabric=پنبه")[0], {"ست ورزشی زنانه", "تیشرت"})
        self.assertEqual(self.names("?fabric=پنبه&fabric=پشم")[0], {"ست ورزشی زنانه", "تیشرت", "پالتو مردانه"})

    def test_season_includes_all_season_products(self):
        self.assertEqual(self.names("?season=summer")[0], {"ست ورزشی زنانه", "تیشرت"})
        self.assertEqual(self.names("?season=winter&season=autumn")[0], {"پالتو مردانه", "شلوار", "تیشرت"})
        self.assertEqual(self.names("?season=all")[0], {"تیشرت"})
        self.assertEqual(self.names("?season=bogus")[0], self.names()[0])      # unknown value is ignored

    def test_price_filter_uses_the_price_to_pay(self):
        # the trousers cost 2,000,000 but are 50% off -> 1,000,000
        self.assertEqual(self.names("?price_min=900000&price_max=1100000")[0], {"ست ورزشی زنانه", "شلوار"})
        self.assertEqual(self.names("?price_max=600000")[0], {"تیشرت"})
        self.assertEqual(self.names("?price_min=2500000")[0], {"پالتو مردانه"})
        _, response = self.names()
        self.assertEqual((response.context["price"]["low"], response.context["price"]["high"]), (500000, 3000000))

    def test_filters_combine_with_and(self):
        self.assertEqual(self.names(f"?category={self.men.slug}&season=winter&fabric=پشم")[0], {"پالتو مردانه"})
        self.assertEqual(self.names(f"?category={self.men.slug}&season=summer&fabric=پشم")[0], set())

    def test_garbage_input_does_not_break_the_page(self):
        names, _ = self.names("?color=abc&size=&price_min=x&price_max=-5&page=zz&sort=nope")
        self.assertEqual(len(names), 4)

    def test_sorting(self):
        def order(sort):
            _, response = self.names(f"?sort={sort}")
            return [item["card"].product.name for item in response.context["items"]]
        asc = order("price_asc")
        self.assertEqual(asc[0], "تیشرت")
        self.assertEqual(asc[-1], "پالتو مردانه")
        self.assertEqual(order("price_desc")[0], "پالتو مردانه")
        self.assertEqual(order("discount")[0], "شلوار")

    def test_chips_and_clear_link(self):
        _, response = self.names(f"?category={self.men.slug}&season=winter")
        self.assertEqual({c["label"] for c in response.context["chips"]}, {"مردانه", "زمستان"})
        _, plain = self.names()
        self.assertEqual(plain.context["chips"], [])

    def test_sidebar_lists_only_options_in_use(self):
        Size.objects.create(name="XXL")                  # no product has it
        Color.objects.create(name="صورتی")
        _, response = self.names()
        ctx = response.context
        self.assertEqual({o["label"] for o in ctx["size_options"]}, {"S", "M"})
        self.assertEqual({o["label"] for o in ctx["color_options"]}, {"مشکی", "زیتونی"})
        self.assertEqual({o["value"] for o in ctx["fabric_options"]}, {"پنبه", "پشم", "جین"})
        self.assertEqual({o["value"] for o in ctx["season_options"]}, {"spring", "summer", "autumn", "winter", "all"})
        self.assertNotIn("غیرفعال", {o["label"] for o in ctx["category_options"]})

    def test_live_counts(self):
        _, response = self.names()
        counts = response.context["counts"]
        self.assertEqual(counts["category"][self.women.slug], 2)          # sport set + trousers (via the subcategory)
        self.assertEqual(counts["category"][self.men.slug], 2)
        self.assertEqual(counts["fabric"]["پنبه"], 2)
        self.assertEqual(counts["season"]["summer"], 2)                    # + the all-season tee
        self.assertEqual(counts["size"][str(self.m.pk)], 1)                # the sport set's M is sold out
        self.assertEqual(counts["color"][str(self.olive.pk)], 1)           # same: only the trousers have olive in stock

    def test_counts_follow_the_other_filters_and_empty_options_are_flagged(self):
        _, response = self.names(f"?category={self.men.slug}")
        counts = response.context["counts"]
        self.assertEqual(counts["fabric"]["پنبه"], 1)                      # only the tee is men's cotton
        self.assertEqual(counts["fabric"]["جین"], 0)
        flagged = {o["value"]: o["empty"] for o in response.context["fabric_options"]}
        self.assertTrue(flagged["جین"])
        self.assertFalse(flagged["پنبه"])
        # options of the same filter are OR-ed: with "men" selected, "women" still shows what it would add
        self.assertEqual(counts["category"][self.women.slug], 2)

    def test_a_selected_option_is_never_flagged_empty(self):
        _, response = self.names(f"?category={self.men.slug}&fabric=جین")
        self.assertEqual(response.context["total"], 0)
        selected = [o for o in response.context["fabric_options"] if o["value"] == "جین"][0]
        self.assertTrue(selected["checked"])
        self.assertFalse(selected["empty"])

    def test_ajax_returns_json_with_results_and_counts(self):
        with translation.override("fa"):
            response = self.client.get(reverse("shop:list") + f"?season=winter", HTTP_X_REQUESTED_WITH="XMLHttpRequest")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/json")
        self.assertIn("no-store", response["Cache-Control"])
        self.assertIn("X-Requested-With", response["Vary"])
        data = response.json()
        self.assertEqual(data["total"], 2)                                 # the coat + the all-season tee
        self.assertEqual(data["chips"], 1)
        self.assertIn("پالتو مردانه", data["results"])
        self.assertNotIn("<html", data["results"])                         # a fragment, not a page
        self.assertEqual(data["counts"]["season"]["winter"], 2)

    def test_plain_request_is_still_a_full_page(self):
        with translation.override("fa"):
            response = self.client.get(reverse("shop:list"))
        self.assertContains(response, "<html")
        self.assertContains(response, 'id="shop-results"')
        self.assertRegex(response.content.decode(), r"js/shop(\.[0-9a-f]+)?\.js")      # hashed under STATIC_MANIFEST

    def test_paging(self):
        for i in range(15):
            Product.objects.create(name=f"محصول {i}", price=Decimal("10"))
        _, response = self.names()
        self.assertEqual(len(response.context["items"]), 12)
        self.assertEqual(response.context["page_obj"].paginator.num_pages, 2)
        self.assertIn("page=2", response.content.decode())
        with translation.override("fa"):
            page2 = self.client.get(reverse("shop:list") + "?page=2")
        self.assertEqual(len(page2.context["items"]), 7)

    def test_renders_in_every_language(self):
        for lang in ("fa", "en", "ar"):
            with translation.override(lang):
                response = self.client.get(reverse("shop:list") + f"?category={self.men.slug}&price_min=1")
            self.assertEqual(response.status_code, 200, lang)
            self.assertContains(response, 'id="shop-filters"')

    def test_season_shows_in_specs_and_is_translated(self):
        with translation.override("en"):
            self.assertEqual(self.set_.localized_season, "Summer")
            self.assertEqual(dict(self.set_.spec_rows).get("Season"), "Summer")
        with translation.override("fa"):
            self.assertEqual(dict(self.set_.spec_rows).get("فصل"), "تابستان")

    def test_other_currency_only_offers_products_with_a_price_in_it(self):
        ProductPrice.objects.create(product=self.tee, currency="USD", price=Decimal("12"))
        with translation.override("en"):
            response = self.client.get(reverse("shop:list"))
        self.assertEqual([i["card"].product.name for i in response.context["items"]], ["تیشرت"])
        self.assertEqual((response.context["price"]["low"], response.context["price"]["high"]), (12, 12))
