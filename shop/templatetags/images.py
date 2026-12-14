from django import template
from django.utils.html import format_html

from shop.images import derivatives, small_url

register = template.Library()


@register.simple_tag
def img_srcset(file, sizes):
    """` srcset="..." sizes="..."` for an <img>, or nothing while the picture has no smaller copies."""
    copies = derivatives(file)
    if not copies:
        return ""
    srcset = ", ".join(f"{url} {width}w" for url, width in copies)
    return format_html(' srcset="{}" sizes="{}"', srcset, sizes)


@register.filter
def thumb(file):
    """URL of a small copy (cart, checkout and other thumbnails)."""
    return small_url(file) if file else ""
