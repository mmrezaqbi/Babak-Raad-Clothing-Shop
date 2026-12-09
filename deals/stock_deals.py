"""
Panel helper for the "تک‌سایزها و تخفیف" screen: the same rule the public site uses (deals/availability.py) -
a colour of a product with only a few sizes left - plus the actions that give those sizes a special price.
"""
from decimal import Decimal

from django.db import transaction

from shop.currency import BASE_CURRENCY, quantize
from shop.models import Product, ProductVariant

from .models import OneSizeOffer, OneSizeOfferPrice


def key_of(product_id, color_id):
    return f"{product_id}-{color_id or 0}"


def parse_key(value):
    try:
        pid, cid = value.split("-")
        return int(pid), (int(cid) or None)
    except (ValueError, AttributeError):
        return None


def low_stock_rows(limit):
    """[{key, product, color, sizes: [{size, units, offer}], total, units}] - colours with 1..limit sizes left."""
    rows = (ProductVariant.objects.filter(product__is_active=True, size__isnull=False)
            .select_related("product", "size", "color").order_by("size__order", "size__name"))
    grouped = {}
    for v in rows:
        grouped.setdefault((v.product_id, v.color_id), []).append(v)

    offers = {}
    for o in OneSizeOffer.objects.all():
        offers[(o.product_id, o.size_id, o.color_id)] = o

    result = []
    for (pid, cid), variants in grouped.items():
        have = [v for v in variants if v.is_active and v.stock > 0]
        if not (0 < len(have) <= limit and len(have) < len(variants)):
            continue
        result.append({
            "key": key_of(pid, cid), "product": variants[0].product, "color": variants[0].color,
            "total": len(variants), "units": sum(v.stock for v in have),
            "sizes": [{"size": v.size, "units": v.stock,
                       "offer": offers.get((pid, v.size_id, cid)) or offers.get((pid, v.size_id, None))} for v in have],
        })
    result.sort(key=lambda r: (len(r["sizes"]), r["units"], r["product"].name, r["color"].name if r["color"] else ""))
    return result


def _discounted(price, percent, currency):
    return quantize(Decimal(price) * (100 - percent) / 100, currency)


@transaction.atomic
def apply_percent(limit, keys, percent, starts, ends):
    """Special price (percent off the regular price) for every remaining size of the chosen colours. Returns count."""
    wanted = {k for k in (parse_key(x) for x in keys) if k}
    count = 0
    for row in low_stock_rows(limit):
        if (row["product"].pk, row["color"].pk if row["color"] else None) not in wanted:
            continue
        product = row["product"]
        foreign = list(product.currency_prices.all())
        for entry in row["sizes"]:
            offer, _ = OneSizeOffer.objects.update_or_create(
                product=product, size=entry["size"], color=row["color"],
                defaults={"special_price": _discounted(product.price, percent, BASE_CURRENCY),
                          "starts_at": starts, "ends_at": ends, "is_active": True})
            for pp in foreign:
                OneSizeOfferPrice.objects.update_or_create(
                    offer=offer, currency=pp.currency,
                    defaults={"special_price": _discounted(pp.price, percent, pp.currency)})
            count += 1
    return count


@transaction.atomic
def remove_offers(keys):
    """Delete the special prices of the chosen colours (all sizes). Returns how many offers were removed."""
    removed = 0
    for pid, cid in filter(None, (parse_key(x) for x in keys)):
        removed += OneSizeOffer.objects.filter(product_id=pid, color_id=cid).delete()[0]
    return removed
