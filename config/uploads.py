"""
Checks for every file uploaded into a model FileField / ImageField (panel, inline rows and /admin/):
size, real content (not just the name) and picture dimensions.
"""
import os
import warnings

from django.core.exceptions import ValidationError
from django.db.models import FileField
from PIL import Image

MB = 1024 * 1024
MAX_IMAGE_BYTES = 10 * MB
MAX_VIDEO_BYTES = 100 * MB
MAX_SIDE = 10_000               # pixels
MAX_PIXELS = 40_000_000         # width x height, also bounds the memory needed to decode it

# Real format (as Pillow detects it) -> the extensions a file of that format may have.
IMAGE_EXTENSIONS = {
    "JPEG": {".jpg", ".jpeg", ".jfif"},
    "MPO": {".jpg", ".jpeg"},           # JPEG with a second frame, produced by some phones
    "PNG": {".png"},
    "WEBP": {".webp"},
    "GIF": {".gif"},
    "AVIF": {".avif"},
    "ICO": {".ico"},
}
VIDEO_EXTENSIONS = {".mp4", ".m4v", ".mov", ".webm"}
_MP4_BOXES = {b"ftyp", b"moov", b"mdat", b"wide", b"free", b"skip"}
_WEBM_MAGIC = b"\x1a\x45\xdf\xa3"


def check_image(file, extension):
    """None if `file` really is an allowed picture with this extension, else the error message."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(file) as image:
                kind, (width, height) = image.format, image.size
                if width > MAX_SIDE or height > MAX_SIDE or width * height > MAX_PIXELS:
                    return "ابعاد تصویر بیش از حد بزرگ است (حداکثر ۱۰٬۰۰۰ پیکسل در هر ضلع و ۴۰ مگاپیکسل)."
                image.verify()
    except Exception:       # Pillow raises many kinds of errors for broken or disguised files
        return "این فایل یک تصویر سالم نیست."
    if extension not in IMAGE_EXTENSIONS.get(kind, ()):
        return "نوع واقعی تصویر مجاز نیست یا با پسوند فایل نمی‌خواند (JPG، PNG، WEBP، GIF، AVIF یا ICO)."
    return None


def check_video(file, extension):
    head = file.read(12)
    looks_right = head.startswith(_WEBM_MAGIC) if extension == ".webm" else head[4:8] in _MP4_BOXES
    return None if looks_right else "محتوای فایل با یک ویدیوی MP4 / MOV / WEBM نمی‌خواند."


def validate_upload(value):
    """Model field validator. Files that are already stored are left alone."""
    if not value or getattr(value, "_committed", True):
        return
    file = value.file
    extension = os.path.splitext(value.name)[1].lower()
    is_video = extension in VIDEO_EXTENSIONS
    if not is_video and not any(extension in allowed for allowed in IMAGE_EXTENSIONS.values()):
        raise ValidationError("این نوع فایل مجاز نیست.")
    if file.size > (MAX_VIDEO_BYTES if is_video else MAX_IMAGE_BYTES):
        raise ValidationError("حجم فایل بیش از حد مجاز است (تصویر ۱۰ مگابایت، ویدیو ۱۰۰ مگابایت).")
    position = file.tell()
    file.seek(0)
    try:
        error = (check_video if is_video else check_image)(file, extension)
    finally:
        file.seek(position)
    if error:
        raise ValidationError(error)


def protect_file_fields(models):
    """
    Attach validate_upload to every file field of `models`. Done at start-up on the field instances, so new fields
    are covered automatically and no migration is needed.
    """
    for model in models:
        for field in model._meta.fields:
            if isinstance(field, FileField) and validate_upload not in field.validators:
                field.validators.append(validate_upload)
