from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from cart.service import get_cart
from payments.models import PaymentSettings, PaymentTransaction
from payments.services import PaymentError, payable_gateways, start_payment

from .forms import PAYMENT_METHOD_LABELS, PAYMENT_STATUS_LABELS, STATUS_LABELS, CheckoutForm
from .models import Order
from .services import OrderError, create_order
from shop.currency import format_money
from shop.templatetags.money import localize_digits


def checkout(request):
    cart = get_cart(request)
    if cart is not None and any(l.product.is_active and not l.has_price for l in cart.lines()):
        messages.error(request, _("Some items have no price in the selected currency."))
        return redirect("cart:detail")
    if cart is None or not cart.available_lines:
        messages.error(request, _("Your cart is empty."))
        return redirect("cart:detail")

    methods, gateways = PaymentSettings.load().options(cart.currency)
    if not methods:
        messages.error(request, _("Online payment is not available right now. Please try again later."))
        return redirect("cart:detail")

    if request.method == "POST":
        form = CheckoutForm(request.POST, methods=methods, gateways=gateways,
                            shipping_language=request.LANGUAGE_CODE, shipping_currency=cart.currency,
                            merchandise_total=cart.total)
        if request.POST.get("currency", cart.currency) != cart.currency:
            messages.error(request, _("The order currency has changed. Please review the new amount and submit again."))
        elif form.is_valid():
            data = dict(form.cleaned_data)
            gateway_id = data.pop("gateway", None)
            try:
                order = create_order(cart, data, request)
            except OrderError as exc:
                messages.error(request, str(exc))
                return redirect("cart:detail")
            if order.payment_method == Order.PaymentMethod.ONLINE and order.total > 0:
                try:
                    return start_payment(request, order, gateway_id)    # straight to the bank
                except PaymentError as exc:                             # the order is kept; it can be paid later
                    messages.error(request, str(exc))
            return redirect("orders:confirmation", token=order.token)
    else:
        form = CheckoutForm(methods=methods, gateways=gateways,
                            shipping_language=request.LANGUAGE_CODE, shipping_currency=cart.currency,
                            merchandise_total=cart.total)
    shipping_options = form.shipping_options
    for option in shipping_options:
        option["fee_display"] = localize_digits(format_money(option["fee"], cart.currency, request.LANGUAGE_CODE), request.LANGUAGE_CODE)
        option["total_display"] = localize_digits(format_money(cart.total + option["fee"], cart.currency, request.LANGUAGE_CODE), request.LANGUAGE_CODE)
    return render(request, "checkout.html", {
        "form": form, "cart": cart, "cart_lines": cart.lines(), "shipping_options": shipping_options,
        "checkout_total": cart.total + (shipping_options[0]["fee"] if shipping_options else 0),
    })


def confirmation(request, token):
    """The unguessable token in the URL is what authorises guests to see their order."""
    order = get_object_or_404(Order.objects.prefetch_related("items"), token=token)
    paid_with = order.transactions.filter(status=PaymentTransaction.Status.PAID).first()
    last = order.transactions.first()
    return render(request, "order-confirmation.html", {
        "order": order,
        "gateways": payable_gateways(order),
        "paid_transaction": paid_with,
        "payment_pending_check": bool(last and last.status in ("unknown", "verifying")),
        "payment_status_label": PAYMENT_STATUS_LABELS.get(order.payment_status, order.get_payment_status_display()),
        "status_label": STATUS_LABELS.get(order.status, order.get_status_display()),
        "payment_method_label": PAYMENT_METHOD_LABELS.get(order.payment_method, order.get_payment_method_display()),
    })


@require_POST
def pay(request, token):
    """(Re)start the online payment of an existing order; the token authorises guests, like the confirmation page."""
    order = get_object_or_404(Order, token=token)
    try:
        return start_payment(request, order, request.POST.get("gateway"))
    except PaymentError as exc:
        messages.error(request, str(exc))
    return redirect("orders:confirmation", token=order.token)
