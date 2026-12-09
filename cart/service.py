"""Request <-> Cart glue. The cart id lives in the session, which survives login."""
from shop.currency import get_currency

from .models import Cart

SESSION_KEY = "cart_id"


def get_cart(request, create=False):
    """The visitor's cart (or None), priced in the request's currency."""
    cart = _find_cart(request, create)
    if cart is not None:
        cart.currency = get_currency(request)
    return cart


def _find_cart(request, create):
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        if create:
            cart, _ = Cart.objects.get_or_create(user=user)
            return cart
        return Cart.objects.filter(user=user).first()

    cart_id = request.session.get(SESSION_KEY)
    cart = Cart.objects.filter(pk=cart_id, user__isnull=True).first() if cart_id else None
    if cart is None and create:
        cart = Cart.objects.create()
        request.session[SESSION_KEY] = cart.pk
    return cart
