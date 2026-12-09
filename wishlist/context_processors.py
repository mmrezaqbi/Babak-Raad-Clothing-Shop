from .service import compare_ids, wishlist_ids


def lists(request):
    """`wishlist_ids` / `compare_ids` (for the active state of the buttons) and the header counters."""
    wished, compared = wishlist_ids(request), compare_ids(request)
    return {
        "wishlist_ids": set(wished), "compare_ids": set(compared),
        "wishlist_count": len(wished), "compare_count": len(compared),
    }
