"""
Pictures sent to the try-on service. The customer's photo is only held in memory: it is checked, rotated by its
EXIF tag, stripped of all metadata (GPS position ...) and shrunk, then sent on. It is never saved on our server.
"""
from io import BytesIO

from PIL import Image, ImageOps

MAX_UPLOAD_BYTES = 15 * 1024 * 1024      # what a customer may upload (phone cameras make big files)
MAX_API_BYTES = 10 * 1024 * 1024         # the API's limit per picture
MAX_PIXELS = 60_000_000                  # refuse absurdly big pictures before decoding them
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
PERSON_MAX_SIDE = 2048
GARMENT_MAX_SIDE = 1600
PERSON_MIN_SIDE = 300


class ImageProblem(ValueError):
    """The picture cannot be used. `code` is one of: unreadable, format, too_big, too_small."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def normalize(fileobj, *, max_side, min_side=0, name="image"):
    """A checked, upright, metadata-free JPEG: (filename, bytes, content_type). Raises ImageProblem."""
    try:
        probe = Image.open(fileobj)
        fmt, (width, height) = probe.format, probe.size
        probe.verify()
    except Exception as exc:                       # any parser error means "not a usable picture"
        raise ImageProblem("unreadable") from exc
    if fmt not in ALLOWED_FORMATS:
        raise ImageProblem("format")
    if width * height > MAX_PIXELS:
        raise ImageProblem("too_big")
    if min(width, height) < min_side:
        raise ImageProblem("too_small")

    try:
        fileobj.seek(0)
        image = Image.open(fileobj)
        image.load()
        image = ImageOps.exif_transpose(image)
        if image.mode in ("RGBA", "LA", "P"):      # transparency -> white background
            image = image.convert("RGBA")
            flat = Image.new("RGB", image.size, "white")
            flat.paste(image, mask=image.split()[-1])
            image = flat
        else:
            image = image.convert("RGB")
        image.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
        out = BytesIO()
        image.save(out, "JPEG", quality=90, optimize=True)      # a new file: no EXIF / GPS data is carried over
    except Exception as exc:
        raise ImageProblem("unreadable") from exc
    data = out.getvalue()
    if len(data) > MAX_API_BYTES:
        raise ImageProblem("too_big")
    return f"{name}.jpg", data, "image/jpeg"


def person_photo(uploaded):
    if uploaded.size > MAX_UPLOAD_BYTES:
        raise ImageProblem("too_big")
    return normalize(uploaded, max_side=PERSON_MAX_SIDE, min_side=PERSON_MIN_SIDE, name="person")


def garment_photos(product, limit=3):
    """The product's own pictures (active language first), as [(filename, bytes, content_type)]. Unusable ones are skipped."""
    photos = []
    for file, _alt in product.gallery_images():
        if len(photos) >= limit:
            break
        try:
            with file.storage.open(file.name, "rb") as handle:
                data = handle.read(MAX_UPLOAD_BYTES + 1)
            if len(data) > MAX_UPLOAD_BYTES:
                continue
            photos.append(normalize(BytesIO(data), max_side=GARMENT_MAX_SIDE, name=f"garment-{len(photos) + 1}"))
        except (ImageProblem, OSError):
            continue
    return photos
