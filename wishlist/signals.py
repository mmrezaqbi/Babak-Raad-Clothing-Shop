from django.contrib.auth.signals import user_logged_in
from django.dispatch import receiver

from shop.models import Product

from .models import WishlistItem
from .service import WISHLIST_KEY


@receiver(user_logged_in)
def merge_guest_wishlist(sender, request, user, **kwargs):
    """When a visitor logs in, move the products they saved as a guest onto their account."""
    if request is None:
        return
    guest_ids = request.session.pop(WISHLIST_KEY, None)
    if not guest_ids:
        return
    for product in Product.objects.filter(pk__in=guest_ids, is_active=True):
        WishlistItem.objects.get_or_create(user=user, product=product)
