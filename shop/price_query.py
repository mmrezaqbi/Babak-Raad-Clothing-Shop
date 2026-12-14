"""
The price rules of `Product.price_in` written as SQL, so products can be filtered, sorted, counted and paged by
the price the customer pays without loading the whole catalogue into Python.

Keep this file in step with `Product.price_in` / `Product.final_price` (shop/models.py);
shop/test_performance.py compares the two on every combination of discount settings.
"""
from decimal import Decimal

from django.db.models import Case, DecimalField, Exists, F, FilteredRelation, OuterRef, Q, Value, When
from django.db.models.functions import Round
from django.utils import timezone

from .currency import BASE_CURRENCY, CURRENCIES
from .models import Product, ProductVariant

MONEY = DecimalField(max_digits=20, decimal_places=6)


def priced_products(currency, now=None):
    """
    Active products that have a price in `currency`, annotated with
    `db_regular` (list price), `db_final` (price to pay) and `db_percent` (discount shown on the card).
    """
    now = now or timezone.now()
    qs = Product.objects.filter(is_active=True)
    if currency == BASE_CURRENCY:
        regular, special = "price", "special_price"
    else:
        # at most one row per product and currency (unique constraint), so the join never duplicates products
        qs = qs.annotate(cp=FilteredRelation("currency_prices", condition=Q(currency_prices__currency=currency))
                         ).filter(cp__isnull=False)
        regular, special = "cp__price", "cp__special_price"

    window = ((Q(sale_starts_at__isnull=True) | Q(sale_starts_at__lte=now))
              & (Q(sale_ends_at__isnull=True) | Q(sale_ends_at__gte=now)))
    discounted = Round(F(regular) * (Value(100) - F("discount_percent")) / Value(Decimal("100")),
                       CURRENCIES[currency][1], output_field=MONEY)
    return qs.annotate(db_regular=F(regular)).annotate(
        db_final=Case(
            When(window & Q(**{f"{special}__isnull": False}), then=F(special)),
            When(window & Q(discount_percent__gt=0), then=discounted),
            default=F(regular),
            output_field=MONEY,
        ),
    ).annotate(
        db_percent=Case(
            When(Q(db_final__lt=F("db_regular"), db_regular__gt=0),
                 then=Round((F("db_regular") - F("db_final")) * Value(Decimal("100")) / F("db_regular"),
                            output_field=MONEY)),
            default=Value(Decimal("0")),
            output_field=MONEY,
        ),
    )


def variants_of_product(**filters):
    """EXISTS(a variant of the outer product matching `filters`)."""
    return Exists(ProductVariant.objects.filter(product_id=OuterRef("pk"), **filters))


def in_stock_q():
    """The rule of the cards: products without variants are always buyable, others need an active stocked one."""
    return ~Q(variants_of_product()) | Q(variants_of_product(is_active=True, stock__gt=0))


def price_ordering(sort):
    """ORDER BY of the sort keys used by the shop and the deals page."""
    return {
        "price_asc": ("db_final", "-pk"),
        "price_desc": ("-db_final", "-pk"),
        "discount": ("-db_percent", "-pk"),
    }.get(sort, ("-created_at", "-pk"))
