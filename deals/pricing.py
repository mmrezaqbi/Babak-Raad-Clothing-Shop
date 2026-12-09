"""
How a single-size price changes the price of a cart line.

cart.models.CartItem._prices calls ``find_offer`` and ``apply_offer`` so the price shown on the deals page is the
price the customer really pays (cart, checkout, order, payment). An offer never raises a price: if the product is
already cheaper than the offer (for example a deeper product discount), the cheaper price wins.
"""
from .availability import remaining_sizes, sizes_by_color
from .models import SingleSizeOffer


def find_offer(product_id, size_id, color_id):
    """The single-size price that applies to this product + size + colour right now, or None."""
    if not size_id:
        return None
    offer = (SingleSizeOffer.objects.filter(product_id=product_id, color_id=color_id)
             .prefetch_related("prices").first())
    if offer is None:
        return None
    variants = sizes_by_color(product_id=product_id, color_id=color_id).get((product_id, color_id), [])
    have = remaining_sizes(variants, offer.max_sizes)
    return offer if any(v.size_id == size_id for v in have) else None


def apply_offer(prices, offer, currency):
    """
    `prices` is Product.price_in(currency): (regular, price to pay) or None.
    Returns it unchanged, or (regular, offer price) when the offer gives a lower price in this currency.
    """
    if prices is None or offer is None:
        return prices
    price = offer.price_in(currency)
    if price is None or price >= prices[1]:
        return prices
    return prices[0], price
