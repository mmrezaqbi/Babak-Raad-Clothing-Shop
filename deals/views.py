from urllib.parse import urlencode

from django.conf import settings
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import render
from django.urls import reverse
from django.utils.translation import get_language, gettext as _
from django.views.decorators.http import require_GET

from blog.homepage import catalog_cards
from blog.search import _page_links, _product_items
from dashboard.models import SiteSettings
from shop.currency import get_currency, label as currency_label

from .availability import low_stock_map
from .models import DealsPageSettings
from .selectors import (SORTS, absolute_url, biggest_percent, category_filter, discounted_products, in_categories,
                        sale_end, single_size_cards, sorted_ids, structured_data)

OG_LOCALES = {"fa": "fa_IR", "en": "en_US", "ar": "ar_AR"}


def _copy(cfg):
    """The texts of the page: what was typed in the panel, or a translated default when it was left empty."""
    return {
        "badge": cfg.badge,
        "title": cfg.title or _("Hot Deals"),
        "subtitle": cfg.subtitle or _("Discounted products and the last remaining sizes, at special prices."),
        "discounts_title": cfg.discounts_title or _("Discounted products"),
        "discounts_subtitle": cfg.discounts_subtitle,
    }


@require_GET
def deals_page(request):
    """templates/deals.html: discounted products + single sizes. Everything is managed in the panel."""
    cfg = DealsPageSettings.cached()
    user = request.user
    staff = user.is_authenticated and user.is_staff
    if not cfg.is_enabled and not staff:
        raise Http404

    currency = get_currency(request)
    language = (get_language() or "fa")[:2]
    copy = _copy(cfg)

    sort = request.GET.get("sort")
    sort = sort if sort in SORTS else cfg.default_sort

    discounted = discounted_products(currency) if cfg.show_discounts else None
    deal_count = discounted.count() if discounted is not None else 0
    chips, covers = category_filter(discounted) if (cfg.show_category_filter and deal_count) else ([], {})
    category = request.GET.get("category", "").strip()
    products = discounted
    if category in covers:
        products = in_categories(discounted, covers[category])
    else:
        category = ""

    ids = sorted_ids(products, sort) if products is not None else []
    page = Paginator(ids, cfg.per_page).get_page(request.GET.get("page"))
    page.object_list = catalog_cards(list(page.object_list), currency)     # only this page is loaded
    items = _product_items(list(page.object_list))
    low = low_stock_map([it["card"].product.pk for it in items], cfg.low_stock_max_sizes)
    for it in items:
        it["low"] = low.get(it["card"].product.pk, [])
    onesize = single_size_cards(currency)

    # ---- numbers for the hero ----
    percents = [o["percent"] for o in onesize]
    hero_cards = []
    if deal_count:
        percents.append(biggest_percent(discounted))
        hero_cards = catalog_cards(list(sorted_ids(discounted, "discount")[:3]), currency)

    # ---- links that keep the filter (sort / category) ----
    query = {}
    if category:
        query["category"] = category
    if sort != cfg.default_sort:
        query["sort"] = sort
    base_qs = urlencode(query)

    # ---- SEO ----
    site = SiteSettings.cached()
    site_name = site.site_name or "Babak Raad"
    is_variant = bool(query)                       # a filtered / re-sorted copy of the page
    page_no = page.number if page.paginator.num_pages > 1 else 1
    here = absolute_url(request.path)
    noindex = cfg.noindex or is_variant or not cfg.is_enabled
    if noindex:
        canonical = ""                             # never "noindex" and "the real page is over there" together
    else:
        canonical = cfg.canonical_url or here + (f"?page={page_no}" if page_no > 1 else "")
    robots = "noindex, follow" if noindex else "index, follow, max-image-preview:large"

    seo_title = cfg.seo_title or f"{copy['title']} - {site_name}"
    description = cfg.meta_description or copy["subtitle"]
    keywords = ", ".join(cfg.keyword_list)

    def first_image():
        if cfg.og_image:
            return cfg.og_image.url
        if cfg.hero_image:
            return cfg.hero_image.url
        if site.og_image:
            return site.og_image.url
        for card in hero_cards:
            if card.image:
                return card.image.url
        return ""

    og_image = first_image()
    og_image = absolute_url(og_image) if og_image else ""

    jsonld = ""
    if cfg.structured_data:
        jsonld = structured_data(
            name=copy["title"], description=description, url=here,
            home_url=absolute_url(reverse("home")), home_name=_("Home"), site_name=site_name, language=language,
            image=og_image,
            products=[{"url": it["card"].product.get_absolute_url(), "name": it["card"].product.localized_name,
                       "image": it["card"].image.url if it["card"].image else ""} for it in items],
        )

    return render(request, "deals.html", {
        "cfg": cfg, "copy": copy, "currency": currency, "currency_label": currency_label(currency, language),
        "sort": sort, "sorts": [(k, _(label)) for k, label in _sort_labels()], "category": category,
        "category_chips": chips, "base_qs": base_qs,
        "items": items, "page_obj": page, "pages": _page_links(page) if page.paginator.num_pages > 1 else [],
        "total": page.paginator.count, "deal_count": deal_count,
        "onesize": onesize, "hero_cards": hero_cards,
        "max_percent": max(percents) if percents else 0,
        "countdown_end": sale_end(discounted) if cfg.show_countdown and deal_count else None,
        "preview_only": not cfg.is_enabled,
        "seo": {
            "title": seo_title, "description": description, "keywords": keywords, "robots": robots,
            "canonical": canonical, "alternates": canonical == here,       # only the plain first page, canonical to itself
            "og_image": og_image,
            "og_locale": OG_LOCALES.get(language, language), "site_name": site_name, "url": here,
            "jsonld": jsonld,
        },
    })


def _sort_labels():
    """(key, English label): the same texts the shop uses, so they are already translated."""
    return (("discount", "Biggest discount"), ("newest", "Newest first"),
            ("price_asc", "Price: low to high"), ("price_desc", "Price: high to low"))
