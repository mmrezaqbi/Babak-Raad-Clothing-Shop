from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F
from django.utils.translation import gettext as _

from shop.models import ProductVariant

from .attribution import attribution_for_order
from .models import Order, OrderItem, ShippingMethod


class OrderError(Exception):
    """Base class: the order could not be placed (message is safe to show the customer)."""


class EmptyCartError(OrderError):
    """Nothing purchasable in the cart."""


class OutOfStockError(OrderError):
    """A line is no longer valid or its stock ran out."""


def _error_text(exc):
    return " ".join(exc.messages)


@transaction.atomic
def create_order(cart, data, request=None):
    """
    Turn a cart into an order: re-validate every line, reserve stock, snapshot names and
    prices, attach the visitor's traffic source, then empty the cart. All or nothing.
    """
    all_lines = list(cart.lines())
    for line in all_lines:
        if line.product.is_active and not line.has_price:
            # Never drop an item silently just because it has no price in this currency.
            raise OrderError(_("“%(name)s” has no price in the selected currency. Remove it or change the currency.") % {"name": line.product.name})
    lines = [line for line in all_lines if line.is_available]
    if not lines:
        raise EmptyCartError(_("Your cart is empty or its products are no longer available."))
    merchandise_paid = sum((line.line_total for line in lines), Decimal("0"))
    shipping_method = data.get("shipping_method")
    language = (getattr(request, "LANGUAGE_CODE", None) or "fa").split("-")[0]
    country = (data.get("country") or "").strip().upper()
    if shipping_method is None:
        shipping_method = next((method for method in ShippingMethod.objects.prefetch_related("rates")
                                if method.eligible(language, cart.currency, country)), None)
    if shipping_method is None or not shipping_method.eligible(language, cart.currency, country):
        raise OrderError(_("The selected shipping method is no longer available for this destination."))
    data["shipping_method"] = shipping_method
    shipping_cost = shipping_method.quote(cart.currency, merchandise_paid)
    if shipping_cost is None:
        raise OrderError(_("The selected shipping method has no price in this currency."))
    for line in lines:
        try:
            line.full_clean()  # size/colour/quantity/stock must still be valid
        except ValidationError as exc:
            raise OutOfStockError(f"«{line.product.name}»: {_error_text(exc)}") from exc

    # Reserve stock atomically; the conditional UPDATE can never oversell, even with parallel orders.
    for line in lines:
        variant = line.variant
        if variant is None:
            continue
        reserved = ProductVariant.objects.filter(pk=variant.pk, stock__gte=line.quantity)\
            .update(stock=F("stock") - line.quantity)
        if not reserved:
            raise OutOfStockError(_("Not enough stock for “%(name)s” (%(variant)s).") % {
                "name": line.product.name, "variant": f"{variant.size or ''} {variant.color or ''}",
            })

    order = Order(**data, created_via=Order.CreatedVia.WEBSITE, currency=cart.currency,
                  shipping_cost=shipping_cost,
                  shipping_method_name=shipping_method.translated("name", language),
                  shipping_delivery_time=shipping_method.translated("delivery_time", language))
    if request is not None:
        if request.user.is_authenticated:
            order.user = request.user
        for field, value in attribution_for_order(request.session).items():
            setattr(order, field, value)

    original = sum((l.line_original_total for l in lines), Decimal("0"))
    paid = sum((l.line_total for l in lines), Decimal("0"))
    order.subtotal = original
    order.discount_total = original - paid
    order.total = paid + order.shipping_cost
    order.save()

    OrderItem.objects.bulk_create([
        OrderItem(
            order=order, product=l.product, variant=l.variant, product_name=l.product.name,
            sku=(l.variant.sku if l.variant and l.variant.sku else l.product.sku) or "",
            size_name=l.size.name if l.size_id else "", color_name=l.color.name if l.color_id else "",
            unit_price=l.unit_price, original_unit_price=l.unit_original_price, quantity=l.quantity,
        )
        for l in lines
    ])
    cart.clear()
    return order
