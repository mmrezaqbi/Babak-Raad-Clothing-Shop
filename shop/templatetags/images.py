from django import template
from django.utils.html import conditional_escape, format_html
from django.utils.safestring import mark_safe

from shop.images import avif_derivatives, derivatives, dimensions, large_url, small_url

register = template.Library()


def _srcset(copies):
    return ", ".join(f"{url} {width}w" for url, width in copies)


@register.simple_tag
def img_srcset(file, sizes):
    """` srcset="..." sizes="..."` for an <img>, or nothing while the picture has no smaller copies."""
    copies = derivatives(file)
    if not copies:
        return ""
    return format_html(' srcset="{}" sizes="{}"', _srcset(copies), sizes)


@register.simple_tag
def avif_source(file, sizes):
    """`<source type="image/avif" ...>` for the start of a <picture>, or nothing while there is no AVIF copy."""
    copies = avif_derivatives(file)
    if not copies:
        return ""
    return format_html('<source type="image/avif" srcset="{}" sizes="{}">', _srcset(copies), sizes)


@register.simple_tag
def img_size(file):
    """` width="W" height="H"` of the real picture: the browser reserves the space before it loads (no layout shift)."""
    size = dimensions(file)
    return format_html(' width="{}" height="{}"', *size) if size else ""


@register.simple_tag
def gallery_data(file):
    """
    data-* attributes of a gallery thumbnail, read by static/js/main.js and the product page script when the
    big picture is swapped: the original (zoom copy), the WebP and AVIF source sets and the picture's size.
    """
    parts = [format_html('data-zoom="{}"', large_url(file))]
    webp, avif = derivatives(file), avif_derivatives(file)
    if webp:
        parts.append(format_html('data-srcset="{}"', _srcset(webp)))
    if avif:
        parts.append(format_html('data-avif="{}"', _srcset(avif)))
    size = dimensions(file)
    if size:
        parts.append(format_html('data-width="{}" data-height="{}"', *size))
    return mark_safe(" ".join(conditional_escape(p) for p in parts))


@register.filter
def large(file):
    """URL of the largest copy (the zoom picture), or of the original when there is none."""
    return large_url(file) if file else ""


@register.filter
def thumb(file):
    """URL of a small copy (cart, checkout and other thumbnails)."""
    return small_url(file) if file else ""
