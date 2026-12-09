from django.contrib.auth.signals import user_logged_in
from django.dispatch import receiver

from .models import Cart
from .service import SESSION_KEY


@receiver(user_logged_in)
def merge_guest_cart(sender, request, user, **kwargs):
    """When a visitor logs in, fold their guest cart into their account cart."""
    if request is None:
        return
    guest_id = request.session.pop(SESSION_KEY, None)
    if not guest_id:
        return
    guest = Cart.objects.filter(pk=guest_id, user__isnull=True).first()
    if guest is None:
        return
    user_cart, _ = Cart.objects.get_or_create(user=user)
    user_cart.merge_from(guest)