"""Addresses that can be picked in the panel's link fields (header menu, footer links...).

The picker never stores a language-specific path. It stores a URL name (``about``, ``cart:detail``) or a token
(``page:<slug>``, ``product:<slug>``, ``category:<slug>``); ``dashboard.models.resolve_link`` turns it into the address of the visitor's
language when the page is rendered.
"""
from urllib.parse import urlencode

from django import forms
from django.urls import NoReverseMatch, reverse
from django.utils import translation
from django.utils.html import format_html, format_html_join
from django.utils.safestring import mark_safe

from .models import SitePage
from .panel_i18n import t

BUILT_IN = (
    ("home", "صفحهٔ اصلی"),
    ("shop:list", "فروشگاه"),
    ("deals:list", "تخفیف‌های ویژه"),
    ("article_list", "مقالات"),
    ("about", "درباره ما"),
    ("cart:detail", "سبد خرید"),
    ("wishlist:list", "علاقه‌مندی‌ها"),
    ("wishlist:compare", "مقایسهٔ محصولات"),
    ("accounts:account", "حساب کاربری"),
    ("accounts:login", "ورود"),
    ("accounts:register", "ثبت‌نام"),
)

PRODUCT_LIMIT = 60
CATEGORY_LIMIT = 100


def _path(name, *args):
    try:
        return reverse(name, args=args)
    except NoReverseMatch:
        return ""


def link_groups():
    """[(group title, [(value, label, path), ...]), ...] — the paths are shown in Persian, the stored value is neutral."""
    from shop.models import Category, Product

    with translation.override("fa"):
        built_in = [(name, label, _path(name)) for name, label in BUILT_IN]
        pages = [(f"page:{p.slug}", p.title or p.slug, _path("site_page", p.slug))
                 for p in SitePage.objects.filter(is_active=True)]
        shop = _path("shop:list")
        categories = [(f"category:{c.slug}", str(c), f"{shop}?{urlencode({'category': c.slug})}")
                      for c in Category.objects.filter(is_active=True).select_related("parent__parent")[:CATEGORY_LIMIT]]
        products = [(f"product:{p.slug}", p.name, _path("shop:product", p.slug))
                    for p in Product.objects.filter(is_active=True).exclude(slug="").order_by("-pk")[:PRODUCT_LIMIT]]
    groups = [("صفحه‌های اصلی سایت", [i for i in built_in if i[2]]),
              ("برگه‌های سایت", pages),
              ("دسته‌بندی‌های فروشگاه", categories),
              ("محصولات (جدیدترین‌ها)", products)]
    return [(title, items) for title, items in groups if items]


PICK_JS = ("var t=document.getElementById(this.dataset.target);"
           "if(this.value){t.value=this.value;t.dispatchEvent(new Event('input',{bubbles:true}));}")


class LinkPickerWidget(forms.TextInput):
    """A text box plus a list of the site's pages and links; choosing one fills the box."""

    def render(self, name, value, attrs=None, renderer=None):
        attrs = dict(attrs or {})
        attrs["class"] = "p-input"
        attrs["dir"] = "ltr"
        attrs["id"] = attrs.get("id") or f"id_{name}"
        box = super().render(name, value, attrs, renderer)
        current = (value or "").strip()

        groups = []
        for title, items in link_groups():
            options = format_html_join(
                "", '<option value="{}"{}>{} — {}</option>',
                ((v, mark_safe(" selected") if v == current else "", t(label), path) for v, label, path in items))
            groups.append(format_html('<optgroup label="{}">{}</optgroup>', t(title), options))

        picker = format_html(
            '<select class="p-input link-picker" data-target="{}" onchange="{}" aria-label="{}">'
            '<option value="">{}</option>{}</select>',
            attrs["id"], PICK_JS, t("انتخاب از فهرست"), t("— انتخاب از برگه‌ها و لینک‌های سایت —"),
            mark_safe("".join(groups)))
        return format_html('<div class="link-picker-box" style="display:grid;gap:.5rem">{}{}</div>', box, picker)
