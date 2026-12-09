"""Helpers of the customer account page: order timeline, ratings, re-ordering."""
import math

from django.core.exceptions import ValidationError
from django.db.models import Avg, Count
from django.utils.translation import gettext_lazy as _

from cart.service import get_cart
from orders.forms import PAYMENT_STATUS_LABELS  # noqa: F401  (used by account_views)
from orders.models import Order
from shop.models import Color, Review, Size

# Order.status -> the CSS class of the coloured badge in main.css (.status.processing / shipped / ...)
ORDER_STATUS_CSS = {
    Order.Status.PENDING: "processing",
    Order.Status.PROCESSING: "processing",
    Order.Status.SHIPPED: "shipped",
    Order.Status.DELIVERED: "delivered",
    Order.Status.CANCELLED: "cancelled",
    Order.Status.RETURNED: "cancelled",
}

REVIEW_STATUS_LABELS = {
    Review.Status.PENDING: _("Awaiting approval"),
    Review.Status.APPROVED: _("Published"),
    Review.Status.REJECTED: _("Rejected"),
}
REVIEW_STATUS_CSS = {
    Review.Status.PENDING: "pending",
    Review.Status.APPROVED: "approved",
    Review.Status.REJECTED: "rejected",
}

# The stages an order goes through. The order is "placed" as soon as the customer submits it.
_STAGES = (
    ("placed", "bi-bag-check", _("Order Confirmed"), _("Your order has been received and confirmed")),
    ("processing", "bi-box-seam", _("Processing"), _("Your order is being prepared for shipment")),
    ("shipped", "bi-truck", _("Shipped"), _("Your order is on its way")),
    ("delivered", "bi-house-door", _("Delivered"), _("Your order has been delivered")),
)
# Index of the stage an order with this status has reached.
_STAGE_OF_STATUS = {
    Order.Status.PENDING: 0,
    Order.Status.PROCESSING: 1,
    Order.Status.SHIPPED: 2,
    Order.Status.DELIVERED: 3,
}
CHECK_ICON = "bi-check-circle-fill"


def order_timeline(order):
    """
    Steps for the "Track Order" panel: [{'title', 'text', 'icon', 'state', 'date'}], where state is
    'completed', 'active' or '' (still to come). Only the date the order was placed is known, so no
    other step shows a date.
    """
    if order.status in (Order.Status.CANCELLED, Order.Status.RETURNED):
        title = _("Cancelled") if order.status == Order.Status.CANCELLED else _("Returned")
        text = _("This order was cancelled") if order.status == Order.Status.CANCELLED \
            else _("This order was returned")
        return [
            {"title": _STAGES[0][2], "text": _STAGES[0][3], "icon": CHECK_ICON, "state": "completed",
             "date": order.created_at},
            {"title": title, "text": text, "icon": "bi-x-circle-fill", "state": "active", "date": None},
        ]

    reached = _STAGE_OF_STATUS.get(order.status, 0)
    steps = []
    for index, (_key, icon, title, text) in enumerate(_STAGES):
        if index < reached or (index == reached and order.status == Order.Status.DELIVERED):
            state = "completed"
        elif index == reached:
            state = "active"
        else:
            state = ""
        steps.append({
            "title": title, "text": text, "state": state,
            "icon": CHECK_ICON if state == "completed" else icon,
            "date": order.created_at if index == 0 else None,
        })
    return steps


def star_parts(average):
    """(full, half, empty) star counts for an average rating, rounded to the nearest half star."""
    halves = max(0, min(10, math.floor(float(average) * 2 + 0.5)))
    full, half = divmod(halves, 2)
    return range(full), range(half), range(5 - full - half)


def rating_map(product_ids):
    """{product_id: {'average', 'count', 'full', 'half', 'empty'}} of approved reviews, in one query."""
    rows = (Review.objects.filter(product_id__in=list(product_ids), status=Review.Status.APPROVED)
            .values("product_id").annotate(average=Avg("rating"), count=Count("id")))
    result = {}
    for row in rows:
        full, half, empty = star_parts(row["average"])
        result[row["product_id"]] = {
            "average": round(row["average"], 1), "count": row["count"],
            "full": full, "half": half, "empty": empty,
        }
    return result


def _options_of(item):
    """(size, colour) of an order line, found through its variant or, failing that, through the saved names."""
    if item.variant_id and item.variant is not None:
        return item.variant.size, item.variant.color
    size = Size.objects.filter(name=item.size_name).first() if item.size_name else None
    color = Color.objects.filter(name=item.color_name).first() if item.color_name else None
    return size, color


def reorder_into_cart(request, order):
    """
    Put the lines of a past order into the visitor's cart again (quantities are cut to what is in stock).
    Returns (added, skipped): lines that went in and lines that are no longer available.
    """
    cart = get_cart(request, create=True)
    added = skipped = 0
    items = order.items.select_related("product", "variant__size", "variant__color")
    for item in items:
        product = item.product
        if product is None or not product.is_active:
            skipped += 1
            continue
        size, color = _options_of(item)
        try:
            line = cart.add(product, size, color, item.quantity, clamp=True)
        except ValidationError:
            line = None
        if line is None:
            skipped += 1
        else:
            added += 1
    return added, skipped


def add_cards_to_cart(request, cards):
    """
    Add the wishlist products that can be bought in one click (no size / colour to choose, in stock).
    Returns (added, skipped).
    """
    cart = get_cart(request, create=True)
    added = skipped = 0
    for card in cards:
        if not card.in_stock or card.needs_options:
            skipped += 1
            continue
        try:
            cart.add(card.product, None, None, 1)
        except ValidationError:
            skipped += 1
        else:
            added += 1
    return added, skipped
