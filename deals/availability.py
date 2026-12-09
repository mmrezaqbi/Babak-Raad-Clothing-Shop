"""
"Which sizes are still available" per colour, for products where only a few sizes are left.

A colour is reported when at least one but at most ``limit`` of its sizes are in stock and at least one of its
sizes is sold out (e.g. 5 sizes, only M and L left). Colours with plenty of sizes, and colours with nothing left,
are not reported, so the notice only appears where a customer could otherwise waste time clicking through sizes.
"""
from collections import defaultdict

from shop.models import ProductVariant


def sizes_by_color(**filters):
    """{(product_id, color_id): [variants that have a size, in size order]}"""
    rows = (ProductVariant.objects.filter(size__isnull=False, **filters)
            .select_related("product", "size", "color").order_by("size__order", "size__name"))
    grouped = defaultdict(list)
    for v in rows:
        grouped[(v.product_id, v.color_id)].append(v)
    return grouped


def remaining_sizes(variants, limit):
    """
    The in-stock variants of one colour when only a few sizes are left: 1..limit sizes in stock and at least one
    other size sold out. Otherwise an empty list.
    """
    have = [v for v in variants if v.is_active and v.stock > 0]
    return have if 0 < len(have) <= limit and len(have) < len(variants) else []


def low_stock_map(product_ids, limit):
    """{product_id: [{'color': Color | None, 'sizes': [Size, ...], 'total': n}, ...]} (only products that have any)."""
    if not limit or limit < 1:
        return {}
    result = defaultdict(list)
    for (product_id, _color_id), variants in sizes_by_color(product_id__in=list(product_ids)).items():
        have = remaining_sizes(variants, limit)
        if have:
            result[product_id].append(
                {"color": variants[0].color, "sizes": [v.size for v in have], "total": len(variants)})
    for entries in result.values():
        entries.sort(key=lambda e: (e["color"].name if e["color"] else ""))
    return dict(result)


def low_stock_for(product, limit):
    return low_stock_map([product.pk], limit).get(product.pk, [])
