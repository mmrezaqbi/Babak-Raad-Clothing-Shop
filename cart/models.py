from decimal import Decimal

from django.conf import settings
from django.core.exceptions import NON_FIELD_ERRORS, ValidationError
from django.db import models, transaction
from django.utils.translation import gettext as _

from shop.currency import BASE_CURRENCY
from shop.models import Color, Product, ProductVariant, Size

MAX_QUANTITY_PER_LINE = 10


class Cart(models.Model):
    """One cart per visitor (anonymous, tracked via session) or per user."""

    # Not stored: the currency totals are computed in. cart.service.get_cart sets it per request.
    currency = BASE_CURRENCY

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, verbose_name="کاربر", null=True, blank=True,
        on_delete=models.CASCADE, related_name="cart",
    )
    created_at = models.DateTimeField("ایجاد", auto_now_add=True)
    updated_at = models.DateTimeField("آخرین تغییر", auto_now=True)

    class Meta:
        verbose_name = "سبد خرید"
        verbose_name_plural = "سبدهای خرید"

    def __str__(self):
        return f"سبد #{self.pk}" + (f" - {self.user}" if self.user_id else " (مهمان)")

    # --- Queries ---------------------------------------------------------
    def lines(self):
        return (self.items.select_related("product", "size", "color")
                .prefetch_related("product__currency_prices").order_by("id"))

    @property
    def available_lines(self):
        return [i for i in self.lines() if i.is_available]

    # --- Totals (always computed live from the product's current price) ----
    @property
    def total_quantity(self):
        return sum(i.quantity for i in self.available_lines)

    @property
    def subtotal(self):
        """Sum of regular prices (before discounts)."""
        return sum((i.line_original_total for i in self.available_lines), Decimal("0"))

    @property
    def total(self):
        """What the customer pays (discounts/special prices applied)."""
        return sum((i.line_total for i in self.available_lines), Decimal("0"))

    @property
    def discount_total(self):
        return self.subtotal - self.total

    @property
    def is_empty(self):
        return not self.items.exists()

    # --- Mutations -------------------------------------------------------
    def merge_from(self, other):
        """Move all lines of `other` into this cart (quantities add up), then delete it."""
        if other.pk == self.pk:
            return
        for line in other.items.all():
            try:
                self.add(line.product, line.size, line.color, line.quantity, clamp=True)
            except ValidationError:
                continue        # no longer sold in this size / colour: drop it rather than break the login
        other.delete()

    @transaction.atomic
    def add(self, product, size=None, color=None, quantity=1, clamp=False):
        """Add (or increase) a line. Raises ValidationError and leaves no trace if it is invalid."""
        item, created = CartItem.objects.get_or_create(
            cart=self, product=product, size=size, color=color,
            defaults={"quantity": 0},
        )
        item.cart = self  # validate in this cart's currency
        new_qty = item.quantity + quantity
        if clamp:  # used when merging carts: take as much as is allowed
            new_qty = min(new_qty, item.max_allowed())
            if new_qty < 1:
                if created:
                    item.delete()
                return None
        item.quantity = new_qty
        item.full_clean()
        item.save()
        return item

    def clear(self):
        self.items.all().delete()


class CartItem(models.Model):
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, verbose_name="محصول", on_delete=models.CASCADE, related_name="+")
    size = models.ForeignKey(Size, verbose_name="سایز", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    color = models.ForeignKey(Color, verbose_name="رنگ", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    quantity = models.PositiveSmallIntegerField("تعداد", default=1)
    added_at = models.DateTimeField("زمان افزودن", auto_now_add=True)

    class Meta:
        verbose_name = "آیتم سبد"
        verbose_name_plural = "آیتم‌های سبد"

    def __str__(self):
        return f"{self.product} x{self.quantity}"

    # --- Stock / variants ------------------------------------------------
    @property
    def variant(self):
        """The ProductVariant this line points at, or None (product without variants)."""
        if not self.product.variants.exists():
            return None
        return ProductVariant.objects.filter(
            product_id=self.product_id, size_id=self.size_id, color_id=self.color_id).first()

    def max_allowed(self):
        """Largest quantity this line may have right now."""
        if not self.product.variants.exists():
            return MAX_QUANTITY_PER_LINE
        v = self.variant
        if v is None or not v.is_active:
            return 0
        return min(MAX_QUANTITY_PER_LINE, v.stock)

    # --- Validation ------------------------------------------------------
    def clean(self):
        errors = {}
        p = self.product
        if not 1 <= self.quantity <= MAX_QUANTITY_PER_LINE:
            errors["quantity"] = _("Quantity must be between 1 and %(max)s.") % {"max": MAX_QUANTITY_PER_LINE}

        if p.variants.exists():
            variants = p.variants.all()
            if variants.filter(size__isnull=False).exists():
                if self.size_id is None:
                    errors["size"] = _("Please select a size.")
            elif self.size_id is not None:
                errors["size"] = _("This product has no sizes.")
            if variants.filter(color__isnull=False).exists():
                if self.color_id is None:
                    errors["color"] = _("Please select a color.")
            elif self.color_id is not None:
                errors["color"] = _("This product has no colors.")
            if not errors:
                v = self.variant
                if v is None or not v.is_active:
                    errors[NON_FIELD_ERRORS] = _("This size and color combination is not available.")
                elif v.stock <= 0:
                    errors[NON_FIELD_ERRORS] = _("This size and color combination is out of stock.")
                elif self.quantity > v.stock and "quantity" not in errors:
                    errors["quantity"] = _("Only %(stock)s left of this combination.") % {"stock": v.stock}
        else:  # product without stock tracking: size/colour just have to be offered by the product
            if p.sizes.exists():
                if self.size_id is None:
                    errors["size"] = _("Please select a size.")
                elif not p.sizes.filter(pk=self.size_id).exists():
                    errors["size"] = _("This size is not available for this product.")
            elif self.size_id is not None:
                errors["size"] = _("This product has no sizes.")
            if p.colors.exists():
                if self.color_id is None:
                    errors["color"] = _("Please select a color.")
                elif not p.colors.filter(pk=self.color_id).exists():
                    errors["color"] = _("This color is not available for this product.")
            elif self.color_id is not None:
                errors["color"] = _("This product has no colors.")
        if not errors and not self.has_price:
            errors[NON_FIELD_ERRORS] = _("This product has no price in the selected currency.")
        if errors:
            raise ValidationError(errors)

    # --- Pricing ---------------------------------------------------------
    @property
    def is_available(self):
        """Counted in totals: active, priced in the cart's currency and (if tracked) in stock."""
        if not self.product.is_active or not self.has_price:
            return False
        if self.product.variants.exists():
            v = self.variant
            return bool(v and v.is_active and v.stock > 0)
        return True

    @property
    def exceeds_stock(self):
        """True when the line asks for more units than are in stock (customer should lower it)."""
        v = self.variant
        return bool(v and self.quantity > v.stock)

    @property
    def _prices(self):
        prices = self.product.price_in(self.cart.currency)
        if prices is None or self.size_id is None:
            return prices
        # a single-size price (deals app) replaces the final price of this size; the memo also keeps it
        # for the rest of create_order, which reserves the stock before it reads the line totals
        from deals.pricing import apply_offer, find_offer
        key = (self.product_id, self.size_id, self.color_id)
        memo = getattr(self, "_offer_memo", None)
        if memo is None or memo[0] != key:
            memo = self._offer_memo = (key, find_offer(*key))
        return apply_offer(prices, memo[1], self.cart.currency)

    @property
    def has_price(self):
        return self._prices is not None

    @property
    def unit_price(self):
        prices = self._prices
        return prices[1] if prices else Decimal("0")

    @property
    def unit_original_price(self):
        prices = self._prices
        return prices[0] if prices else Decimal("0")

    @property
    def line_total(self):
        return self.unit_price * self.quantity

    @property
    def line_original_total(self):
        return self.unit_original_price * self.quantity

    @property
    def has_discount(self):
        return self.unit_price < self.unit_original_price


# Connect signal receivers whenever the app is loaded (works even with a default apps.py).
from . import signals  # noqa: E402,F401