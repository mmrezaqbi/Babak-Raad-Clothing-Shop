"""
Lighter copies of uploaded pictures, so visitors never download a 5 MB original on a phone.

Per picture, in MEDIA_ROOT/_opt/ (the stored original is only replaced by the upload step below):
    <name>.<width>.webp    400 / 800 / 1200 / 1600 px   every browser; used in srcset of <img>
    <name>.<width>.avif    800 / 1200 / 1600 px         about 30 % smaller again; used through <picture>
They are made when a picture is saved in the panel, and for pictures that are already there with:
    python manage.py optimize_images
Pages fall back to the original while a picture has no copy.

Two more rules live here:
  * Upload: a picture wider than MAX_ORIGINAL_SIDE px or heavier than RECOMPRESS_ABOVE bytes is re-saved
    smaller before it is stored (EXIF rotation applied, GPS / camera data dropped, colour profile kept).
  * Clean-up: the copies of a picture are deleted with it, or when it is replaced by another upload.

AVIF can be switched off (slower saves on a weak server) with  IMAGE_AVIF=False  in .env.
"""
import logging
import os
from io import BytesIO

from django.core.files.base import ContentFile
from django.db.models import ImageField
from PIL import Image, ImageOps, features

log = logging.getLogger(__name__)

WIDTHS = (400, 800, 1200, 1600)          # WebP ladder
AVIF_WIDTHS = (800, 1200, 1600)          # AVIF only where its saving is worth the extra file
WEBP_QUALITY = 80
AVIF_QUALITY = 50
AVIF_SPEED = 8                           # 0 = slowest / smallest, 10 = fastest: 8 keeps a save in the panel quick

MAX_ORIGINAL_SIDE = 2400                 # px; enough for the 3x zoom of the product page
RECOMPRESS_ABOVE = 1_500_000             # bytes
JPEG_QUALITY = 85

_PREVIOUS = {width: (WIDTHS[i - 1] if i else 0) for i, width in enumerate(WIDTHS)}


def avif_enabled():
    return os.environ.get("IMAGE_AVIF", "True").lower() in ("1", "true", "yes") and features.check("avif")


def derivative_name(name, width, fmt="webp"):
    return f"_opt/{name}.{width}.{fmt}"


# ---------------------------------------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------------------------------------

def _to_srgb(image):
    """
    Colours of the picture in sRGB, which is what browsers assume for a file without a profile. Phones shoot in
    Display P3 and photographers in Adobe RGB: without this a dark olive turns grey. Returns RGB or RGBA.
    """
    has_alpha = "A" in image.getbands()
    profile = image.info.get("icc_profile")
    if profile and image.mode in ("RGB", "RGBA", "CMYK"):
        try:
            from PIL import ImageCms
            source = ImageCms.ImageCmsProfile(BytesIO(profile))
            if not ImageCms.getProfileDescription(source).strip().lower().startswith("srgb"):
                alpha = image.getchannel("A") if has_alpha else None
                base = image.convert("RGB") if image.mode == "RGBA" else image
                converted = ImageCms.profileToProfile(base, source, ImageCms.createProfile("sRGB"), outputMode="RGB")
                if alpha is not None:
                    converted.putalpha(alpha)
                return converted
        except Exception:                      # an odd profile must not lose the picture: use it as it is
            log.debug("Colour profile not applied", exc_info=True)
    if image.mode in ("RGB", "RGBA"):
        return image
    return image.convert("RGBA" if has_alpha or "transparency" in image.info else "RGB")


def _load(storage, name):
    """The picture as an RGB / RGBA Image, upright; None for animations (kept as they are)."""
    with storage.open(name, "rb") as source:
        image = Image.open(source)
        if getattr(image, "is_animated", False):
            return None
        image = ImageOps.exif_transpose(image)
        image.load()
    return _to_srgb(image)


def dimensions(file):
    """(width, height) of the stored picture, read from the file header only; None when unknown."""
    if not file or not getattr(file, "name", ""):
        return None
    try:
        with file.storage.open(file.name, "rb") as source:
            return Image.open(source).size
    except Exception:
        return None


# ---------------------------------------------------------------------------------------------------------
# Copies
# ---------------------------------------------------------------------------------------------------------

def _encode(image, fmt, width):
    copy = image.copy()
    copy.thumbnail((width, width * 4), Image.Resampling.LANCZOS)      # never enlarges
    buffer = BytesIO()
    if fmt == "avif":
        copy.save(buffer, "AVIF", quality=AVIF_QUALITY, speed=AVIF_SPEED)
    else:
        copy.save(buffer, "WEBP", quality=WEBP_QUALITY, method=4)
    return buffer.getvalue()


def _plan(storage, name):
    """[(format, width)] of the copies that do not exist yet (before the picture's own width is known)."""
    plan = [("webp", w) for w in WIDTHS]
    if avif_enabled():
        plan += [("avif", w) for w in AVIF_WIDTHS]
    return [(fmt, w) for fmt, w in plan if not storage.exists(derivative_name(name, w, fmt))]


def make_derivatives(file):
    """Create the missing WebP / AVIF copies of one image field file; returns how many were written."""
    if not file or not getattr(file, "name", ""):
        return 0
    storage, name = file.storage, file.name
    missing = _plan(storage, name)
    if not missing or not storage.exists(name):
        return 0
    try:
        image = _load(storage, name)
        if image is None:
            return 0
        written = 0
        for fmt, width in missing:
            if image.width <= _PREVIOUS[width]:
                continue                                    # nothing bigger than the step below to offer
            storage.save(derivative_name(name, width, fmt), ContentFile(_encode(image, fmt, width)))
            written += 1
        return written
    except Exception:        # a broken or unsupported file must never break saving a product
        log.warning("Could not optimise image %s", name, exc_info=False)
        return 0


def _existing(file, widths, fmt):
    if not file or not getattr(file, "name", ""):
        return []
    found = []
    for width in widths:
        name = derivative_name(file.name, width, fmt)
        if file.storage.exists(name):
            found.append((file.storage.url(name), width))
    return found


def derivatives(file):
    """[(url, width)] of the WebP copies that exist."""
    return _existing(file, WIDTHS, "webp")


def avif_derivatives(file):
    """[(url, width)] of the AVIF copies that exist."""
    return _existing(file, AVIF_WIDTHS, "avif")


def small_url(file):
    """URL of the smallest copy, or of the original when there is none."""
    copies = derivatives(file)
    return copies[0][0] if copies else file.url


def large_url(file):
    """URL of the largest copy (zoom), or of the original when there is none."""
    copies = derivatives(file)
    return copies[-1][0] if copies else file.url


def delete_derivatives(storage, name):
    for fmt, widths in (("webp", WIDTHS), ("avif", AVIF_WIDTHS)):
        for width in widths:
            try:
                storage.delete(derivative_name(name, width, fmt))
            except Exception:
                log.warning("Could not delete %s", derivative_name(name, width, fmt), exc_info=False)


# ---------------------------------------------------------------------------------------------------------
# Upload: store a lighter original
# ---------------------------------------------------------------------------------------------------------

def compress_upload(file):
    """
    A ContentFile with a lighter copy of a freshly uploaded picture, or None to store it as it is.
    Only JPEG / PNG / WebP photos that are too wide or too heavy are touched; animations, AVIF, GIF and icons are not.
    The new file is never bigger than the upload.
    """
    upload = file.file
    try:
        upload.seek(0)
        size = getattr(upload, "size", None) or len(upload.read())
        upload.seek(0)
        image = Image.open(upload)
        kind = image.format
        if kind not in ("JPEG", "MPO", "PNG", "WEBP") or getattr(image, "is_animated", False):
            return None
        too_wide = max(image.size) > MAX_ORIGINAL_SIDE
        if not too_wide and size <= RECOMPRESS_ABOVE:
            return None

        profile = image.info.get("icc_profile")
        image = ImageOps.exif_transpose(image)
        image.load()
        if too_wide:
            image.thumbnail((MAX_ORIGINAL_SIDE, MAX_ORIGINAL_SIDE), Image.Resampling.LANCZOS)

        stem, extension = os.path.splitext(file.name)
        buffer = BytesIO()
        if kind in ("JPEG", "MPO") or (kind == "PNG" and "A" not in image.getbands() and "transparency" not in image.info):
            # an opaque PNG photo is far smaller as JPEG
            if kind == "PNG":
                extension = ".jpg"
            if image.mode not in ("RGB", "L"):
                image = image.convert("RGB")
            image.save(buffer, "JPEG", quality=JPEG_QUALITY, optimize=True, progressive=True, icc_profile=profile)
        elif kind == "PNG":
            image.save(buffer, "PNG", optimize=True, icc_profile=profile)
        else:
            image.save(buffer, "WEBP", quality=JPEG_QUALITY, method=4, icc_profile=profile)

        data = buffer.getvalue()
        if not too_wide and len(data) >= size:
            return None                                      # no gain: keep the upload
        return ContentFile(data, name=stem + extension)
    except Exception:
        log.warning("Could not compress upload %s", getattr(file, "name", ""), exc_info=False)
        return None
    finally:
        try:
            upload.seek(0)
        except Exception:
            pass


# ---------------------------------------------------------------------------------------------------------
# Signals (connected in shop/apps.py)
# ---------------------------------------------------------------------------------------------------------

def image_fields(model):
    return [f.name for f in model._meta.get_fields() if isinstance(f, ImageField)]


def prepare_on_save(sender, instance, raw=False, update_fields=None, **kwargs):
    """pre_save: shrink new uploads and remember the pictures they replace."""
    if raw:
        return
    instance._replaced_images = []
    for field in image_fields(sender):
        if update_fields is not None and field not in update_fields:
            continue
        file = getattr(instance, field)
        if not file or getattr(file, "_committed", True):
            continue                                         # empty, or the stored file is unchanged
        if instance.pk:
            old = sender._default_manager.filter(pk=instance.pk).values_list(field, flat=True).first()
            if old:
                instance._replaced_images.append((field, old))
        lighter = compress_upload(file)
        if lighter is not None:
            setattr(instance, field, lighter)


def optimize_on_save(sender, instance, raw=False, update_fields=None, **kwargs):
    """post_save: make the copies, and delete the ones of a picture that was replaced."""
    if raw:
        return
    fields = image_fields(sender)
    for field in fields:
        if update_fields is None or field in update_fields:
            make_derivatives(getattr(instance, field))
    current = {getattr(instance, f).name for f in fields if getattr(instance, f)}
    for field, old in getattr(instance, "_replaced_images", ()):
        if old not in current:
            delete_derivatives(sender._meta.get_field(field).storage, old)
    instance._replaced_images = []


def delete_copies_on_delete(sender, instance, **kwargs):
    """post_delete: the copies go with the picture's row."""
    for field in image_fields(sender):
        file = getattr(instance, field)
        if file and file.name:
            delete_derivatives(file.storage, file.name)


OPTIMIZED_MODELS = ("shop.Product", "shop.ProductImage", "shop.Category", "blog.Article")
