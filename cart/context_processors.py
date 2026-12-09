from .service import get_cart


def cart(request):
    """Gives every template `cart_count` and `cart_total` for the header icon."""
    c = get_cart(request)
    if c is None:
        return {"cart_count": 0, "cart_total": 0}
    return {"cart_count": c.total_quantity, "cart_total": c.total}