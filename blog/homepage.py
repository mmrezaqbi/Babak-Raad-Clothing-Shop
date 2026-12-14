"""
Everything the home page shows, read from the database.

Products are priced in the visitor's currency (shop.currency), so in a currency that a
product has no price in, that product is simply not offered on the page.
"""
import re
from dataclasses import dataclass, field
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db.models import Count, F, Q, Sum
from django.utils import timezone

from dashboard.models import HomeHeroSettings
from orders.models import Order, OrderItem
from shop.currency import BASE_CURRENCY
from shop.models import Category, Product
from shop.price_query import priced_products

from .models import Article

NEW_DAYS = 14          # a product is "new" for this many days after it was created
BEST_POOL = 7          # 4 in the Best Sellers grid + 3 in the "Best Sellers" column
CATEGORY_CARDS = 5     # 1 big card + 4 small cards

HEX_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")


@dataclass
class Card:
    """A product as the home page needs it (prices already worked out for one currency)."""
    product: Product
    image: object                 # ImageFieldFile (featured or first gallery image, in the active language) or None
    category: str
    regular: Decimal
    final: Decimal
    on_sale: bool
    percent: int
    in_stock: bool
    needs_options: bool           # size / colour must be chosen first, so no one-click "add to cart"
    is_new: bool
    colors: list = field(default_factory=list)   # [(name, "#rrggbb"), ...]
    ranked: bool = False          # really among the shop's best sellers (not just a top-up)


def _catalog(currency):
    """Active products that have a price in `currency`, with everything a card needs preloaded."""
    qs = Product.objects.filter(is_active=True)
    if currency != BASE_CURRENCY:
        qs = qs.filter(currency_prices__currency=currency)
    return qs.prefetch_related("currency_prices", "colors", "sizes", "variants", "gallery", "categories")


def _card(product, currency):
    prices = product.price_in(currency)
    if prices is None:
        return None
    regular, final = prices

    on_sale = final < regular
    percent = 0
    if on_sale and regular:
        percent = int(((regular - final) / regular * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))

    image = product.display_image
    category = next(iter(product.categories.all()), None)
    sizes, colors = list(product.sizes.all()), list(product.colors.all())
    variants = list(product.variants.all())

    return Card(
        product=product,
        image=image or None,
        category=category.localized_name if category else "",
        regular=regular,
        final=final,
        on_sale=on_sale,
        percent=percent,
        in_stock=(not variants) or any(v.is_active and v.stock > 0 for v in variants),
        needs_options=bool(sizes or colors),
        is_new=product.created_at >= timezone.now() - timedelta(days=NEW_DAYS),
        colors=[(c.localized_name, c.hex_code) for c in colors if HEX_COLOR.match(c.hex_code or "")],
    )


def _cards(products, currency):
    return [c for c in (_card(p, currency) for p in products) if c is not None]


def catalog_cards(product_ids, currency):
    """Cards for the given product ids, in that order (inactive products and ones without a price are skipped)."""
    products = {p.pk: p for p in _catalog(currency).filter(pk__in=list(product_ids))}
    return _cards([products[i] for i in product_ids if i in products], currency)


def related_cards(product, currency, limit=4):
    """Other active products of the same categories (newest first), topped up with the newest ones."""
    category_ids = list(product.categories.values_list("pk", flat=True))
    cards = []
    if category_ids:
        qs = (_catalog(currency).filter(categories__in=category_ids).exclude(pk=product.pk)
              .distinct().order_by("-created_at", "-pk")[:limit])
        cards = _cards(qs, currency)
    if len(cards) < limit:
        cards += _newest(currency, limit - len(cards), exclude=[product.pk] + [c.product.pk for c in cards])
    return cards


def _newest(currency, limit, exclude=()):
    return _cards(_catalog(currency).exclude(pk__in=exclude).order_by("-created_at", "-pk")[:limit], currency)


def _best_sellers(currency, limit):
    """
    Most units sold (cancelled / returned orders ignored). A young shop with few sales is
    topped up with its newest products so the page never looks empty.
    """
    sold = (
        OrderItem.objects.filter(product__isnull=False)
        .exclude(order__status__in=Order.EXCLUDED_FROM_REVENUE)
        .values("product")
        .annotate(units=Sum("quantity"))
        .order_by("-units", "product")[: limit * 3]   # spare ones: some may be inactive / unpriced
    )
    ranked_ids = [row["product"] for row in sold]
    by_id = {p.pk: p for p in _catalog(currency).filter(pk__in=ranked_ids)}
    cards = _cards([by_id[i] for i in ranked_ids if i in by_id][:limit], currency)
    for card in cards:
        card.ranked = True

    if len(cards) < limit:
        cards += _newest(currency, limit - len(cards), exclude=[c.product.pk for c in cards])
    return cards


def _on_sale(currency, limit):
    """Products whose discount is running right now, biggest discount first."""
    ids = (priced_products(currency).filter(db_final__lt=F("db_regular"))
           .order_by("-db_percent", "-pk").values_list("pk", flat=True)[:limit])
    return catalog_cards(list(ids), currency)


def _categories(currency):
    """Top-level categories that actually have products to show: [{'category', 'count', 'image'}]."""
    roots = list(Category.objects.filter(is_active=True, parent__isnull=True))
    if not roots:
        return []
    children = {}
    for pk, parent_id in Category.objects.values_list("pk", "parent_id"):     # the whole tree in one query
        children.setdefault(parent_id, []).append(pk)

    def descendants(pk):
        ids = [pk]
        for child in children.get(pk, []):
            ids += descendants(child)
        return ids

    covers = {root.pk: descendants(root.pk) for root in roots}
    offered = priced_products(currency)
    counts = Product.categories.through.objects.filter(product_id__in=offered.values("pk")).aggregate(
        **{f"c{pk}": Count("product_id", distinct=True, filter=Q(category_id__in=ids)) for pk, ids in covers.items()})

    result = []
    for category in roots:
        count = counts[f"c{category.pk}"]
        if not count:
            continue
        image = category.image
        if not image:
            with_image = (offered.filter(categories__in=covers[category.pk])
                          .exclude(featured_image__isnull=True).exclude(featured_image="")
                          .order_by("-created_at").first())
            image = with_image.localized_featured_image if with_image else None
        result.append({"category": category, "count": count, "image": image or None})
        if len(result) == CATEGORY_CARDS:
            break
    return result


def _flash_sale(sale_cards):
    """The "flash sale" block: the discounted products, the biggest discount and when the first sale ends."""
    if not sale_cards:
        return None
    now = timezone.now()
    ends = [c.product.sale_ends_at for c in sale_cards if c.product.sale_ends_at and c.product.sale_ends_at > now]
    return {
        "cards": sale_cards,
        "max_percent": max(c.percent for c in sale_cards),
        "ends_at": min(ends) if ends else None,
    }


def _hero_cards(hero, best, currency):
    """
    (big card, [small cards]) of the hero. The products picked in the panel keep their place; an empty slot, or a
    product that is inactive or has no price in this currency, is filled automatically.
    """
    chosen = hero.product_ids
    picked = {c.product.pk: c for c in catalog_cards([pk for pk in chosen if pk], currency)}
    ranked_ids = {c.product.pk for c in best if c.ranked}
    for pk, card in picked.items():
        card.ranked = pk in ranked_ids

    slots = [picked.get(pk) for pk in chosen]
    used = list(picked)
    if slots[0] is None:
        slots[0] = next((c for c in best if c.product.pk not in used), None)
        if slots[0]:
            used.append(slots[0].product.pk)
    fill = iter(_newest(currency, slots[1:].count(None), exclude=used))
    cards = [c for c in [slots[0]] + [s or next(fill, None) for s in slots[1:]] if c]
    # a very small shop may have nothing left for the big card: the first small one takes its place
    return (cards[0] if cards else None), cards[1:]


def build_home(currency):
    """Context for templates/index.html."""
    best = _best_sellers(currency, BEST_POOL)
    hero = HomeHeroSettings.load()
    hero_featured, hero_minis = _hero_cards(hero, best, currency)

    categories = _categories(currency)
    on_sale = _on_sale(currency, 4)
    return {
        "hero": hero,
        "hero_featured": hero_featured,
        "hero_minis": hero_minis,
        "featured_category": categories[0] if categories else None,
        "small_categories": categories[1:],
        "best_sellers": best[:4],
        "best_sellers_more": best[4:],
        "trending": _newest(currency, 3),
        "featured_items": on_sale[:3],
        "flash_sale": _flash_sale(on_sale),
        "latest_articles": list(Article.objects.published().order_by("-published_at", "-pk")[:3]),
    }
