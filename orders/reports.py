"""
Ready-made report queries. Attribution can be 'last' (the visit that led to the order,
the default) or 'first' (how the customer originally found the shop).

Example:
    sales_by_source(start=date(2026, 12, 1), end=date(2026, 12, 31))
"""
from django.db.models import Avg, Count, Sum

from .models import Order


def _base(start, end, only_paid):
    qs = Order.objects.exclude(status__in=Order.EXCLUDED_FROM_REVENUE)
    if only_paid:
        qs = qs.filter(payment_status=Order.PaymentStatus.PAID)
    if start:
        qs = qs.filter(created_at__date__gte=start)
    if end:
        qs = qs.filter(created_at__date__lte=end)
    return qs


def _aggregate(qs, fields):
    # Amounts in different currencies are never added together: every row has its "currency".
    rows = (
        qs.values("currency", *fields)
        .annotate(orders=Count("id"), revenue=Sum("total"), avg_order_value=Avg("total"))
        .order_by("currency", "-revenue")
    )
    return list(rows)


def sales_by_source(start=None, end=None, attribution="last", only_paid=True):
    """Orders / revenue per source (Instagram, Google, Torob, ...)."""
    prefix = "first_" if attribution == "first" else ""
    return _aggregate(_base(start, end, only_paid), [f"{prefix}source__key", f"{prefix}source__name", f"{prefix}channel"])


def sales_by_channel(start=None, end=None, attribution="last", only_paid=True):
    """Orders / revenue per channel (social, paid, organic search, ...)."""
    prefix = "first_" if attribution == "first" else ""
    return _aggregate(_base(start, end, only_paid), [f"{prefix}channel"])


def sales_by_campaign(start=None, end=None, only_paid=True):
    """Orders / revenue per utm_campaign (last touch)."""
    return _aggregate(_base(start, end, only_paid).exclude(campaign=""), ["source__name", "campaign"])
