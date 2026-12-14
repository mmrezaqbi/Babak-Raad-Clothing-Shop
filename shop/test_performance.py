"""
Performance safety net of the shop: the SQL price rules match the Python ones, and the shop / deals pages
cost the same number of queries however large the catalogue is.

    python manage.py test shop.test_performance
"""
import shutil
import tempfile
from datetime import timedelta
from decimal import Decimal
from io import BytesIO
from itertools import product as combinations

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone, translation
from PIL import Image

from .images import avif_derivatives, derivative_name, derivatives
from .models import Category, Color, Product, ProductPrice, ProductVariant, Size
from .price_query import priced_products


class SqlPriceRulesTests(TestCase):
    """`price_query` must give exactly the prices of `Product.price_in`."""

    @classmethod
    def setUpTestData(cls):
        now = timezone.now()
        day = timedelta(days=1)
        windows = [(None, None), (now - day, None), (now + day, None), (None, now - day), (now - day, now + day)]
        prices = [Decimal("0"), Decimal("1005"), Decimal("125001.50"), Decimal("333333")]
        percents = [None, 1, 15, 50, 99]
        specials = [None, Decimal("500"), Decimal("900000")]
        for n, (price, percent, special, (starts, ends)) in enumerate(
                combinations(prices, percents, specials, windows)):
            item = Product.objects.create(
                name=f"p{n}", slug=f"p{n}", sku=f"P{n}", price=price, discount_percent=percent,
                special_price=special, sale_starts_at=starts, sale_ends_at=ends)
            foreign = (price / 1000).quantize(Decimal("0.001")) + Decimal("0.005")
            for currency in ("USD", "OMR", "IQD"):
                ProductPrice.objects.create(product=item, currency=currency, price=foreign,
                                            special_price=None if special is None else foreign / 2)

    def test_same_prices_in_every_currency(self):
        for currency in ("IRT", "USD", "OMR", "IQD"):
            rows = {p.pk: p for p in priced_products(currency)}
            products = Product.objects.prefetch_related("currency_prices")
            self.assertEqual(len(rows), products.count())
            for item in products:
                regular, final = item.price_in(currency)
                percent = 0
                if final < regular:
                    percent = int(((regular - final) / regular * 100).quantize(Decimal("1"), "ROUND_HALF_UP"))
                row = rows[item.pk]
                self.assertEqual((row.db_regular, row.db_final, int(row.db_percent)), (regular, final, percent),
                                 f"{currency} {item.name}")


class CatalogueScaleTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.category = Category.objects.create(name="زنانه", slug="women")
        cls.size = Size.objects.create(name="M")
        cls.color = Color.objects.create(name="مشکی", hex_code="#000000")

    def setUp(self):
        cache.clear()
        translation.activate("fa")

    def add_products(self, count):
        start = Product.objects.count()
        for n in range(start, start + count):
            item = Product.objects.create(name=f"p{n}", slug=f"p{n}", sku=f"P{n}", price=1000 + n,
                                          discount_percent=10, fabric="پنبه", season="summer")
            item.categories.add(self.category)
            item.sizes.add(self.size)
            item.colors.add(self.color)
            ProductVariant.objects.create(product=item, size=self.size, color=self.color, stock=2)

    def queries(self, url):
        self.client.get(url)                      # warm the menu / settings caches
        with CaptureQueriesContext(connection) as captured:
            response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        return response, len(captured)

    def assert_flat(self, url):
        self.add_products(20)
        _, small = self.queries(url)
        self.add_products(180)
        response, large = self.queries(url)
        self.assertLessEqual(large, small + 2)    # +2: page numbers etc., never one query per product
        return response

    def test_shop_page(self):
        url = reverse("shop:list") + f"?size={self.size.pk}&color={self.color.pk}&sort=price_asc"
        response = self.assert_flat(url)
        self.assertEqual(response.context["total"], 200)
        self.assertEqual(len(response.context["page_obj"].object_list), 12)     # only one page is loaded
        self.assertEqual(response.context["counts"]["size"][str(self.size.pk)], 200)

    def test_deals_page(self):
        response = self.assert_flat(reverse("deals:list"))
        self.assertEqual(response.context["total"], 200)
        self.assertLess(len(response.context["page_obj"].object_list), 200)

    @override_settings(SHOP_CACHE_SECONDS=60)
    def test_cached_counts_are_refreshed_when_the_catalogue_changes(self):
        url = reverse("shop:list")
        self.add_products(3)
        response, _ = self.queries(url)
        self.assertEqual(response.context["counts"]["season"]["summer"], 3)
        self.add_products(1)
        response, _ = self.queries(url)
        self.assertEqual(response.context["counts"]["season"]["summer"], 4)
        Product.objects.first().delete()
        response, _ = self.queries(url)
        self.assertEqual(response.context["counts"]["season"]["summer"], 3)


class ImageOptimisationTests(TestCase):
    def test_saving_a_product_makes_small_webp_and_avif_copies(self):
        media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media, ignore_errors=True)
        buffer = BytesIO()
        Image.new("RGB", (1600, 2000), "olive").save(buffer, "JPEG")
        with override_settings(MEDIA_ROOT=media):
            item = Product.objects.create(
                name="x", slug="x", sku="X", price=1,
                featured_image=SimpleUploadedFile("photo.jpg", buffer.getvalue(), "image/jpeg"))
            file = item.featured_image
            self.assertEqual([width for _, width in derivatives(file)], [400, 800, 1200, 1600])
            self.assertEqual([width for _, width in avif_derivatives(file)], [800, 1200, 1600])
            with file.storage.open(derivative_name(file.name, 400)) as small:
                self.assertEqual(Image.open(small).size, (400, 500))
            self.assertContains(self.client.get(reverse("shop:list")), f"{file.url}.400.webp".replace(
                "/media/", "/media/_opt/") + " 400w")

    def test_a_broken_file_does_not_stop_the_save(self):
        media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media, ignore_errors=True)
        with override_settings(MEDIA_ROOT=media), self.assertLogs("shop.images", "WARNING"):
            item = Product.objects.create(
                name="y", slug="y", sku="Y", price=1,
                featured_image=SimpleUploadedFile("broken.jpg", b"not an image", "image/jpeg"))
        self.assertIsNotNone(item.pk)
