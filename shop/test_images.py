"""
Pictures: WebP / AVIF copies, lighter originals on upload, clean-up, and the markup of the product page.

    python manage.py test shop.test_images
"""
import shutil
import tempfile
from decimal import Decimal
from io import BytesIO, StringIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import translation
from PIL import Image

from . import images
from .admin import FILENAME_ALT
from .models import Product, ProductImage


def jpeg(size=(1600, 2000), colour="olive", **options):
    buffer = BytesIO()
    Image.new("RGB", size, colour).save(buffer, "JPEG", **options)
    return buffer.getvalue()


def noisy_jpeg(size):
    """A photo-like picture (random noise does not compress), so the file is heavy."""
    import os
    image = Image.frombytes("RGB", size, os.urandom(size[0] * size[1] * 3))
    buffer = BytesIO()
    image.save(buffer, "JPEG", quality=95)
    return buffer.getvalue()


class MediaCase(TestCase):
    def setUp(self):
        media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media, ignore_errors=True)
        override = override_settings(MEDIA_ROOT=media)
        override.enable()
        self.addCleanup(override.disable)
        self.addCleanup(translation.activate, "fa")

    def product(self, data, name="photo.jpg", **extra):
        return Product.objects.create(name="x", slug="x", sku="X", price=Decimal("1"),
                                      featured_image=SimpleUploadedFile(name, data, "image/jpeg"), **extra)


class CopiesTests(MediaCase):
    def test_ladder_depends_on_the_picture_width(self):
        small = self.product(jpeg((300, 400)), "small.jpg").featured_image
        self.assertEqual([w for _, w in images.derivatives(small)], [400])     # 300 px: only the first step
        mid = Product.objects.create(name="m", slug="m", sku="M", price=1,
                                     featured_image=SimpleUploadedFile("mid.jpg", jpeg((1000, 1250)), "image/jpeg")).featured_image
        self.assertEqual([w for _, w in images.derivatives(mid)], [400, 800, 1200])      # 1000 px: no 1600
        self.assertEqual([w for _, w in images.avif_derivatives(mid)], [800, 1200])

    def test_avif_copy_is_a_real_avif(self):
        file = self.product(jpeg()).featured_image
        with file.storage.open(images.derivative_name(file.name, 800, "avif")) as source:
            image = Image.open(source)
            self.assertEqual((image.format, image.size), ("AVIF", (800, 1000)))

    def test_avif_can_be_switched_off(self):
        with unittest_env("IMAGE_AVIF", "False"):
            file = self.product(jpeg()).featured_image
        self.assertEqual(images.avif_derivatives(file), [])
        self.assertEqual(len(images.derivatives(file)), 4)

    def test_plain_srgb_colours_are_kept(self):
        data = jpeg((900, 900), (107, 142, 35))
        file = self.product(data).featured_image
        with file.storage.open(images.derivative_name(file.name, 400)) as source:
            r, g, b = Image.open(source).convert("RGB").getpixel((10, 10))
        self.assertAlmostEqual(r, 107, delta=6)
        self.assertAlmostEqual(g, 142, delta=6)
        self.assertAlmostEqual(b, 35, delta=8)

    def test_command_creates_missing_copies_and_is_repeatable(self):
        from django.core.management import call_command
        file = self.product(jpeg()).featured_image
        images.delete_derivatives(file.storage, file.name)
        self.assertEqual(images.derivatives(file), [])
        call_command("optimize_images", stdout=StringIO())
        self.assertEqual(len(images.derivatives(file)), 4)
        self.assertEqual(images.make_derivatives(file), 0)


class UploadTests(MediaCase):
    def test_a_huge_photo_is_stored_smaller(self):
        data = jpeg((4000, 3000), quality=95)
        item = self.product(data)
        stored = item.featured_image
        with stored.storage.open(stored.name) as source:
            self.assertEqual(max(Image.open(source).size), images.MAX_ORIGINAL_SIDE)
        self.assertLess(stored.size, len(data))

    def test_a_normal_photo_is_stored_untouched(self):
        data = jpeg((1600, 2000))
        item = self.product(data)
        with item.featured_image.storage.open(item.featured_image.name) as source:
            self.assertEqual(source.read(), data)

    def test_a_heavy_photo_within_the_size_limit_is_recompressed(self):
        data = noisy_jpeg((1400, 1400))
        self.assertGreater(len(data), images.RECOMPRESS_ABOVE)
        item = self.product(data)
        self.assertLess(item.featured_image.size, len(data))

    def test_exif_rotation_is_applied_and_gps_dropped(self):
        image = Image.new("RGB", (3000, 2000), "olive")
        exif = Image.Exif()
        exif[0x0112] = 6                                     # rotate 90 degrees when shown
        exif[0x010F] = "SecretCam"
        buffer = BytesIO()
        image.save(buffer, "JPEG", exif=exif)
        item = self.product(buffer.getvalue())
        with item.featured_image.storage.open(item.featured_image.name) as source:
            stored = Image.open(source)
            self.assertEqual(stored.size[0] < stored.size[1], True)          # now upright
            self.assertNotIn(0x010F, stored.getexif())

    def test_opaque_png_photo_becomes_jpeg_but_transparent_png_stays_png(self):
        buffer = BytesIO()
        Image.new("RGB", (3000, 2000), "olive").save(buffer, "PNG")
        opaque = Product.objects.create(name="o", slug="o", sku="O", price=1,
                                        featured_image=SimpleUploadedFile("a.png", buffer.getvalue(), "image/png"))
        self.assertTrue(opaque.featured_image.name.endswith(".jpg"))
        buffer = BytesIO()
        Image.new("RGBA", (3000, 2000), (0, 0, 0, 0)).save(buffer, "PNG")
        clear = Product.objects.create(name="c", slug="c", sku="C", price=1,
                                       featured_image=SimpleUploadedFile("b.png", buffer.getvalue(), "image/png"))
        self.assertTrue(clear.featured_image.name.endswith(".png"))

    def test_animated_gif_is_left_alone(self):
        frames = [Image.new("P", (3000, 3000), i) for i in range(2)]
        buffer = BytesIO()
        frames[0].save(buffer, "GIF", save_all=True, append_images=frames[1:])
        item = Product.objects.create(name="g", slug="g", sku="G", price=1,
                                      featured_image=SimpleUploadedFile("a.gif", buffer.getvalue(), "image/gif"))
        with item.featured_image.storage.open(item.featured_image.name) as source:
            self.assertEqual(Image.open(source).size, (3000, 3000))


class CleanUpTests(MediaCase):
    def test_copies_are_deleted_with_the_product(self):
        item = self.product(jpeg())
        file = item.featured_image
        self.assertTrue(file.storage.exists(images.derivative_name(file.name, 400)))
        item.delete()
        self.assertFalse(file.storage.exists(images.derivative_name(file.name, 400)))
        self.assertFalse(file.storage.exists(images.derivative_name(file.name, 800, "avif")))

    def test_copies_of_a_replaced_picture_are_deleted(self):
        item = self.product(jpeg(colour="olive"), "first.jpg")
        first = item.featured_image.name
        storage = item.featured_image.storage
        item.featured_image = SimpleUploadedFile("second.jpg", jpeg(colour="navy"), "image/jpeg")
        item.save()
        self.assertNotEqual(item.featured_image.name, first)
        self.assertFalse(storage.exists(images.derivative_name(first, 400)))
        self.assertTrue(storage.exists(images.derivative_name(item.featured_image.name, 400)))

    def test_saving_without_a_new_picture_keeps_the_copies(self):
        item = self.product(jpeg())
        name = item.featured_image.name
        item.name = "renamed"
        item.save()
        self.assertTrue(item.featured_image.storage.exists(images.derivative_name(name, 400)))


class ProductPageMarkupTests(MediaCase):
    def page(self, item):
        with translation.override("fa"):
            return self.client.get(item.get_absolute_url())

    def test_main_picture_has_avif_webp_size_and_priority(self):
        item = self.product(jpeg())
        html = self.page(item).content.decode()
        self.assertIn('<source type="image/avif"', html)
        self.assertIn(".800.avif 800w", html)
        self.assertIn(".1200.webp 1200w", html)
        self.assertIn('width="1600" height="2000"', html)
        self.assertIn('fetchpriority="high"', html)
        self.assertIn("<picture>", html)

    def test_thumbnails_use_small_copies_and_carry_swap_data(self):
        item = self.product(jpeg())
        ProductImage.objects.create(product=item, image=SimpleUploadedFile("g1.jpg", jpeg((1200, 1500)), "image/jpeg"),
                                    alt_text="نمای پشت")
        html = self.page(item).content.decode()
        self.assertIn('class="thumbnail-wrapper thumbnail-item active"', html)
        self.assertRegex(html, r'<img src="[^"]*_opt/products/gallery/g1[^"]*\.400\.webp" alt="نمای پشت"')
        self.assertIn('data-srcset="', html)
        self.assertIn('data-avif="', html)
        self.assertIn('data-width="1200" data-height="1500"', html)

    def test_page_works_for_pictures_without_copies(self):
        item = Product.objects.create(name="n", slug="n", sku="N", price=1, featured_image="products/featured/none.jpg")
        response = self.page(item)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'src="/media/products/featured/none.jpg"')
        self.assertNotContains(response, '<source type="image/avif"')

    def test_first_cards_of_the_shop_are_not_lazy(self):
        for n in range(4):
            Product.objects.create(name=f"p{n}", slug=f"p{n}", sku=f"P{n}", price=1,
                                   featured_image=SimpleUploadedFile(f"p{n}.jpg", jpeg((900, 900)), "image/jpeg"))
        with translation.override("fa"):
            html = self.client.get(reverse("shop:list")).content.decode()
        self.assertEqual(html.count('class="main-image img-fluid"'), 4)
        self.assertEqual(html.count('fetchpriority="high" decoding="async"'), 2)


class AltTextTests(TestCase):
    def test_file_names_are_not_accepted_as_alt_text(self):
        for bad in ("IMG_1234.jpg", "dsc0012.JPG", "photo 2.png", "IMG_4567", "ست ورزشی.jpg"):
            self.assertTrue(FILENAME_ALT.match(bad), bad)
        for good in ("ست ورزشی زیتونی، نمای جلو", "Olive tracksuit, front view", "Image of a coat"):
            self.assertFalse(FILENAME_ALT.match(good), good)


from contextlib import contextmanager


@contextmanager
def unittest_env(name, value):
    import os
    old = os.environ.get(name)
    os.environ[name] = value
    try:
        yield
    finally:
        if old is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = old
