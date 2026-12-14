"""
Smaller WebP copies of uploaded pictures.

Phones then download a 400 / 800 px file instead of the original upload. The copies live in
MEDIA_ROOT/_opt/ (the originals are never touched). They are made when a picture is saved in the panel,
and for pictures that are already there with:  python manage.py optimize_images
Pages fall back to the original while a picture has no copy.
"""
import logging
from io import BytesIO

from django.core.files.base import ContentFile
from django.db.models import ImageField
from PIL import Image, ImageOps

log = logging.getLogger(__name__)

WIDTHS = (400, 800)
QUALITY = 80


def derivative_name(name, width):
    return f"_opt/{name}.{width}.webp"


def make_derivatives(file):
    """Create the missing WebP copies of one image field file; returns how many were written."""
    if not file or not getattr(file, "name", ""):
        return 0
    storage, name = file.storage, file.name
    missing = [w for w in WIDTHS if not storage.exists(derivative_name(name, w))]
    if not missing or not storage.exists(name):
        return 0
    try:
        with storage.open(name, "rb") as source:
            image = Image.open(source)
            if getattr(image, "is_animated", False):       # keep animations as they are
                return 0
            image = ImageOps.exif_transpose(image)
            image.load()
        if image.mode not in ("RGB", "RGBA"):
            image = image.convert("RGBA" if "transparency" in image.info or "A" in image.mode else "RGB")

        written = 0
        for width in missing:
            if width != WIDTHS[0] and image.width <= WIDTHS[0]:
                continue                                    # nothing bigger to offer
            copy = image.copy()
            copy.thumbnail((width, width * 4), Image.Resampling.LANCZOS)      # never enlarges
            buffer = BytesIO()
            copy.save(buffer, "WEBP", quality=QUALITY, method=4)
            storage.save(derivative_name(name, width), ContentFile(buffer.getvalue()))
            written += 1
        return written
    except Exception:        # a broken or unsupported file must never break saving a product
        log.warning("Could not optimise image %s", name, exc_info=False)
        return 0


def derivatives(file):
    """[(url, width)] of the copies that exist."""
    if not file or not getattr(file, "name", ""):
        return []
    found = []
    for width in WIDTHS:
        name = derivative_name(file.name, width)
        if file.storage.exists(name):
            found.append((file.storage.url(name), width))
    return found


def small_url(file):
    """URL of the smallest copy, or of the original when there is none."""
    copies = derivatives(file)
    return copies[0][0] if copies else file.url


def image_fields(model):
    return [f.name for f in model._meta.get_fields() if isinstance(f, ImageField)]


def optimize_on_save(sender, instance, raw=False, update_fields=None, **kwargs):
    """post_save receiver (connected in shop/apps.py)."""
    if raw:
        return
    for field in image_fields(sender):
        if update_fields is None or field in update_fields:
            make_derivatives(getattr(instance, field))


OPTIMIZED_MODELS = ("shop.Product", "shop.ProductImage", "shop.Category", "blog.Article")
