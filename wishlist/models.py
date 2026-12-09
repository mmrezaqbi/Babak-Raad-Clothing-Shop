from django.conf import settings
from django.db import models

from shop.models import Product


class WishlistItem(models.Model):
    """A product a signed-in customer saved for later. Guests keep theirs in the session (see service.py)."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="کاربر", on_delete=models.CASCADE, related_name="wishlist_items",
    )
    product = models.ForeignKey(
        Product, verbose_name="محصول", on_delete=models.CASCADE, related_name="wishlist_items",
    )
    created_at = models.DateTimeField("زمان افزودن", auto_now_add=True)

    class Meta:
        verbose_name = "مورد علاقه‌مندی"
        verbose_name_plural = "علاقه‌مندی‌ها"
        ordering = ["-created_at", "-pk"]
        constraints = [models.UniqueConstraint(fields=["user", "product"], name="wishlist_unique_user_product")]

    def __str__(self):
        return f"{self.user} ♥ {self.product}"


from . import signals  # noqa: E402,F401
