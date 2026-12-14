"""Everything the deals page shows, read from the database (same card objects as the home page and the shop)."""
import json
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db.models import Count, Exists, F, Max, Min, OuterRef, Q
from django.utils import timezone

from shop.models import Category, Product
from shop.price_query import in_stock_q, price_ordering, priced_products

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

def discounted_products(currency):
    """
    The products whose discount is running right now and that can be bought (in stock, priced), as a queryset:
    nothing is loaded until a page of it is shown.
    """
    return priced_products(currency).filter(in_stock_q(), db_final__lt=F("db_regular"))


def sorted_ids(products, sort):
    """Product ids in the chosen order (unknown sort = biggest discount)."""
    sort = sort if sort in ("price_asc", "price_desc", "newest") else "discount"
    return products.order_by(*price_ordering(sort)).values_list("pk", flat=True)


def biggest_percent(products):
    return int(products.aggregate(value=Max("db_percent"))["value"] or 0)


def category_filter(products):
    """
    ([{'slug', 'name', 'count'}], {slug: {category ids it covers}}): the top-level categories that have at least
    one of `products`, so the visitor can narrow the deals down.
    """
    children = {}
    for pk, parent_id in Category.objects.values_list("pk", "parent_id"):     # the whole tree in one query
        children.setdefault(parent_id, []).append(pk)

    def descendants(pk):
        ids = {pk}
        for child in children.get(pk, []):
            ids |= descendants(child)
        return ids

    roots = list(Category.objects.filter(is_active=True, parent__isnull=True))
    if not roots:
        return [], {}
    all_covers = {root.pk: descendants(root.pk) for root in roots}
    counts = Product.categories.through.objects.filter(product_id__in=products.values("pk")).aggregate(
        **{f"c{pk}": Count("product_id", distinct=True, filter=Q(category_id__in=sorted(ids)))
           for pk, ids in all_covers.items()})

    chips, covers = [], {}
    for root in roots:
        count = counts[f"c{root.pk}"]
        if count:
            covers[root.slug] = all_covers[root.pk]
            chips.append({"slug": root.slug, "name": root.localized_name, "count": count})
    return chips, covers


def in_categories(products, ids):
    links = Product.categories.through.objects.filter(product_id=OuterRef("pk"), category_id__in=sorted(ids))
    return products.filter(Exists(links))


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

def sale_end(products):
    """The nearest product-discount end date still in the future, or None."""
    return products.aggregate(value=Min("sale_ends_at", filter=Q(sale_ends_at__gt=timezone.now())))["value"]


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
