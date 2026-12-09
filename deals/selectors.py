"""Everything the deals page shows, read from the database (same card objects as the home page and the shop)."""
import json
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db.models import Q
from django.utils import timezone

from blog.homepage import _cards, _catalog
from shop.models import Category

from .availability import remaining_sizes
from .models import SORT_CHOICES, SingleSizeOffer

SORTS = dict(SORT_CHOICES)


def percent_off(regular, price):
    if not regular or price >= regular:
        return 0
    return int(((regular - price) / regular * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


# ---------------------------------------------------------------------------
# Discounted products
# ---------------------------------------------------------------------------

def discounted_cards(currency):
    """Cards of the products whose discount is running right now and that can be bought (in stock, priced)."""
    products = (
        _catalog(currency)
        .filter(Q(special_price__isnull=False) | Q(discount_percent__isnull=False)
                | Q(currency_prices__special_price__isnull=False))
        .distinct()
    )
    return [c for c in _cards(products, currency) if c.on_sale and c.in_stock]


def sort_cards(cards, sort):
    if sort == "price_asc":
        return sorted(cards, key=lambda c: (c.final, -c.product.pk))
    if sort == "price_desc":
        return sorted(cards, key=lambda c: (-c.final, -c.product.pk))
    if sort == "newest":
        return sorted(cards, key=lambda c: (c.product.created_at, c.product.pk), reverse=True)
    return sorted(cards, key=lambda c: (-c.percent, -c.product.pk))      # "discount"


def category_filter(cards):
    """
    ([{'slug', 'name', 'count'}], {slug: {category ids it covers}}): the top-level categories that have at least
    one of `cards`, so the visitor can narrow the deals down.
    """
    chips, covers = [], {}
    for root in Category.objects.filter(is_active=True, parent__isnull=True):
        ids = set(root.get_descendant_ids())
        count = sum(1 for c in cards if ids & {cat.pk for cat in c.product.categories.all()})
        if count:
            covers[root.slug] = ids
            chips.append({"slug": root.slug, "name": root.localized_name, "count": count})
    return chips, covers


def in_categories(cards, ids):
    return [c for c in cards if ids & {cat.pk for cat in c.product.categories.all()}]


# ---------------------------------------------------------------------------
# Single sizes
# ---------------------------------------------------------------------------

def single_size_cards(currency):
    """
    The colours that have a saved single-size price and can be bought at it now, newest price first:
    [{'offer', 'product', 'image', 'color', 'sizes', 'regular', 'price', 'percent', 'left'}]
    A colour is left out when it was sold out or restocked, when it has no price in `currency`, or when the
    product is already at least as cheap.
    """
    offers = (
        SingleSizeOffer.objects.filter(product__is_active=True)
        .select_related("product", "color")
        .prefetch_related("prices", "product__currency_prices", "product__variants__size", "product__gallery")
    )
    result = []
    for offer in offers:
        product = offer.product
        prices = product.price_in(currency)
        price = offer.price_in(currency)
        if prices is None or price is None or price >= prices[1]:
            continue
        variants = sorted((v for v in product.variants.all() if v.size_id and v.color_id == offer.color_id),
                          key=lambda v: (v.size.order, v.size.name))
        have = remaining_sizes(variants, offer.max_sizes)
        if not have:
            continue
        result.append({
            "offer": offer, "product": product, "image": product.display_image, "color": offer.color,
            "sizes": [v.size for v in have], "left": sum(v.stock for v in have),
            "regular": prices[0], "price": price, "percent": percent_off(prices[0], price),
        })
    return result


# ---------------------------------------------------------------------------
# Page-level helpers
# ---------------------------------------------------------------------------

def sale_end(cards):
    """The nearest product-discount end date still in the future, or None."""
    now = timezone.now()
    ends = [c.product.sale_ends_at for c in cards if c.product.sale_ends_at and c.product.sale_ends_at > now]
    return min(ends) if ends else None


def absolute_url(path):
    return path if path.startswith("http") else settings.SITE_URL.rstrip("/") + path


def structured_data(*, name, description, url, home_url, home_name, site_name, language, image, products):
    """schema.org JSON-LD (CollectionPage + BreadcrumbList + ItemList), ready to put inside <script>."""
    page = {
        "@type": "CollectionPage", "@id": f"{url}#page", "url": url, "name": name,
        "description": description, "inLanguage": language,
        "isPartOf": {"@type": "WebSite", "name": site_name, "url": home_url},
    }
    if image:
        page["primaryImageOfPage"] = {"@type": "ImageObject", "url": image}
    graph = [
        page,
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": home_name, "item": home_url},
            {"@type": "ListItem", "position": 2, "name": name, "item": url},
        ]},
    ]
    if products:
        graph.append({
            "@type": "ItemList", "name": name, "numberOfItems": len(products),
            "itemListElement": [
                {"@type": "ListItem", "position": i, "url": absolute_url(p["url"]), "name": p["name"],
                 **({"image": absolute_url(p["image"])} if p.get("image") else {})}
                for i, p in enumerate(products, 1)
            ],
        })
    # "<" is escaped so the text can never close the <script> tag
    return json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False).replace("<", "\\u003c")
