from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from shop.models import Color, Product, Size

from .models import CartItem
from .service import get_cart


def _wants_json(request):
    return request.headers.get("X-Requested-With") == "XMLHttpRequest" or "application/json" in request.headers.get("Accept", "")


def _summary(cart):
    return {
        "count": cart.total_quantity if cart else 0,
        "subtotal": str(cart.subtotal) if cart else "0",
        "discount": str(cart.discount_total) if cart else "0",
        "total": str(cart.total) if cart else "0",
        "currency": cart.currency if cart else None,
    }


def _respond(request, ok, message, cart, status=200):
    if _wants_json(request):
        return JsonResponse({"ok": ok, "message": message, **_summary(cart)}, status=status if not ok else 200)
    if not ok:
        messages.error(request, message)
    target = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()},
                                           require_https=request.is_secure()):
        target = "cart:detail"
    return redirect(target)


def _error_text(exc):
    return " ".join(m for msgs in exc.message_dict.values() for m in msgs) if hasattr(exc, "error_dict") else " ".join(exc.messages)


def cart_detail(request):
    cart = get_cart(request)
    return render(request, "cart.html", {"cart": cart, "cart_lines": cart.lines() if cart else []})


def _posted_id(request, name):
    """A primary key from the form, or None (anything else would crash the query)."""
    value = request.POST.get(name, "")
    return value if value.isdecimal() and len(value) < 19 else None


@require_POST
def cart_add(request, product_id):
    product = get_object_or_404(Product, pk=product_id, is_active=True)
    size = Size.objects.filter(pk=_posted_id(request, "size")).first()
    color = Color.objects.filter(pk=_posted_id(request, "color")).first()
    try:
        quantity = int(request.POST.get("quantity", 1))
    except ValueError:
        quantity = 1
    cart = get_cart(request, create=True)
    try:
        cart.add(product, size, color, quantity)
    except ValidationError as exc:
        return _respond(request, False, _error_text(exc), cart, status=400)
    return _respond(request, True, _("Added to your cart."), cart)


@require_POST
def cart_update(request, item_id):
    cart = get_cart(request)
    item = get_object_or_404(CartItem, pk=item_id, cart=cart) if cart else None
    if item is None:
        return _respond(request, False, _("Item not found."), cart, status=404)
    item.cart = cart  # validate in the request's currency
    try:
        item.quantity = int(request.POST.get("quantity", item.quantity))
        if item.quantity <= 0:
            item.delete()
        else:
            item.full_clean()
            item.save()
    except (ValueError, ValidationError) as exc:
        return _respond(request, False, _error_text(exc) if isinstance(exc, ValidationError) else _("Invalid quantity."), cart, status=400)
    return _respond(request, True, _("Your cart has been updated."), cart)


@require_POST
def cart_remove(request, item_id):
    cart = get_cart(request)
    if cart:
        CartItem.objects.filter(pk=item_id, cart=cart).delete()
    return _respond(request, True, _("Item removed."), cart)


@require_POST
def cart_clear(request):
    cart = get_cart(request)
    if cart:
        cart.clear()
    return _respond(request, True, _("Your cart has been cleared."), cart)