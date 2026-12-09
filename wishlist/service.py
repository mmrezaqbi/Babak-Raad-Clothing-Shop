"""
Wishlist and compare list.

* Wishlist: stored in the database for signed-in customers, in the session for guests
  (signals.py folds the guest list into the account on login).
* Compare list: always in the session, at most COMPARE_MAX products.
"""
from .models import WishlistItem

WISHLIST_KEY = "wishlist_ids"
COMPARE_KEY = "compare_ids"
COMPARE_MAX = 4


def _session_ids(request, key):
    ids = []
    for value in request.session.get(key, []):
        try:
            value = int(value)
        except (TypeError, ValueError):
            continue
        if value not in ids:
            ids.append(value)
    return ids


# --- Wishlist ------------------------------------------------------------

def wishlist_ids(request):
    """Product ids on the visitor's wishlist, newest first."""
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        return list(WishlistItem.objects.filter(user=user).values_list("product_id", flat=True))
    return list(reversed(_session_ids(request, WISHLIST_KEY)))


def toggle_wishlist(request, product):
    """Add the product if it is not on the wishlist, remove it otherwise. Returns True when added."""
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        item, created = WishlistItem.objects.get_or_create(user=user, product=product)
        if not created:
            item.delete()
        return created
    ids = _session_ids(request, WISHLIST_KEY)
    if product.pk in ids:
        ids.remove(product.pk)
        added = False
    else:
        ids.append(product.pk)
        added = True
    request.session[WISHLIST_KEY] = ids
    return added


# --- Compare list --------------------------------------------------------

def compare_ids(request):
    return _session_ids(request, COMPARE_KEY)


def toggle_compare(request, product):
    """
    Returns (in_list, ok). ok is False when the list is full and the product could not be added.
    """
    ids = compare_ids(request)
    if product.pk in ids:
        ids.remove(product.pk)
        request.session[COMPARE_KEY] = ids
        return False, True
    if len(ids) >= COMPARE_MAX:
        return False, False
    ids.append(product.pk)
    request.session[COMPARE_KEY] = ids
    return True, True


def clear_compare(request):
    request.session[COMPARE_KEY] = []
