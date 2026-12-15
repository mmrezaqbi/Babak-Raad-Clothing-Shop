import secrets
from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator, RegexValidator
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import F
from django.utils import timezone

from shop.currency import BASE_CURRENCY, CURRENCIES
from shop.models import Product, ProductVariant


# ---------------------------------------------------------------------------
# Traffic sources (editable from the admin, so new platforms need no code)
# ---------------------------------------------------------------------------

class Channel(models.TextChoices):
    DIRECT = "direct", "مستقیم"
    ORGANIC_SEARCH = "organic_search", "جست‌وجوی ارگانیک"
    PAID = "paid", "تبلیغات پولی"
    SOCIAL = "social", "شبکه اجتماعی"
    MESSAGING = "messaging", "پیام‌رسان"
    PRICE_COMPARISON = "price_comparison", "مقایسه قیمت"
    MARKETPLACE = "marketplace", "بازارگاه / نیازمندی"
    EMAIL = "email", "ایمیل"
    REFERRAL = "referral", "ارجاع از سایت دیگر"
    OFFLINE = "offline", "سفارش دستی (تلفن/حضوری)"
    OTHER = "other", "سایر"


class TrafficSource(models.Model):
    """A named origin of orders: Instagram, Google, Torob, Telegram, phone call..."""
    key = models.SlugField("کلید", max_length=40, unique=True,
                           help_text="شناسه انگلیسی ثابت، مثل instagram یا torob")
    name = models.CharField("نام نمایشی", max_length=80)
    channel = models.CharField("کانال", max_length=20, choices=Channel.choices, default=Channel.OTHER)
    is_active = models.BooleanField("فعال", default=True)
    order = models.PositiveSmallIntegerField("ترتیب", default=0)

    class Meta:
        ordering = ["order", "name"]
        verbose_name = "منبع ورود"
        verbose_name_plural = "منابع ورود"

    def __str__(self):
        return self.name


class SourceRule(models.Model):
    """How a visit is recognised as coming from a source."""
    class MatchType(models.TextChoices):
        UTM_SOURCE = "utm_source", "مقدار utm_source"
        REFERRER_HOST = "referrer_host", "دامنه ارجاع‌دهنده (Referrer)"
        CLICK_ID = "click_id", "پارامتر کلیک (مثل gclid)"

    source = models.ForeignKey(TrafficSource, on_delete=models.CASCADE, related_name="rules")
    match_type = models.CharField("نوع تطبیق", max_length=20, choices=MatchType.choices)
    pattern = models.CharField(
        "الگو", max_length=100,
        help_text="برای دامنه می‌توان از * استفاده کرد، مثل *.instagram.com یا google.*",
    )
    order = models.PositiveSmallIntegerField("اولویت", default=0)

    class Meta:
        ordering = ["order", "id"]
        verbose_name = "قانون تشخیص منبع"
        verbose_name_plural = "قوانین تشخیص منبع"

    def __str__(self):
        return f"{self.get_match_type_display()}: {self.pattern} → {self.source}"


# ---------------------------------------------------------------------------
# Order
# ---------------------------------------------------------------------------

def make_token():
    return secrets.token_urlsafe(16)


def generate_order_number():
    prefix = f"BK{timezone.localdate():%y%m%d}"
    for _ in range(10):
        number = f"{prefix}-{secrets.randbelow(10000):04d}"
        if not Order.objects.filter(number=number).exists():
            return number
    return f"{prefix}-{secrets.token_hex(3).upper()}"


class Order(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "در انتظار"
        PROCESSING = "processing", "در حال پردازش"
        SHIPPED = "shipped", "ارسال شده"
        DELIVERED = "delivered", "تحویل داده شده"
        CANCELLED = "cancelled", "لغو شده"
        RETURNED = "returned", "مرجوع شده"

    class PaymentStatus(models.TextChoices):
        UNPAID = "unpaid", "پرداخت نشده"
        PAID = "paid", "پرداخت شده"
        FAILED = "failed", "ناموفق"
        REFUNDED = "refunded", "بازگشت وجه"

    class PaymentMethod(models.TextChoices):
        ONLINE = "online", "پرداخت آنلاین"
        CARD_TO_CARD = "card_to_card", "کارت به کارت"
        COD = "cash_on_delivery", "پرداخت در محل"

    class CreatedVia(models.TextChoices):
        WEBSITE = "website", "وب‌سایت"
        ADMIN = "admin", "ثبت دستی در ادمین"

    # Revenue reports ignore these statuses.
    EXCLUDED_FROM_REVENUE = (Status.CANCELLED, Status.RETURNED)

    number = models.CharField("شماره سفارش", max_length=30, unique=True, editable=False)
    token = models.CharField("توکن دسترسی", max_length=40, unique=True, default=make_token, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="کاربر", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="orders",
    )
    created_via = models.CharField("روش ثبت", max_length=10, choices=CreatedVia.choices, default=CreatedVia.WEBSITE)

    # --- Status ----------------------------------------------------------
    status = models.CharField("وضعیت سفارش", max_length=12, choices=Status.choices, default=Status.PENDING)
    payment_status = models.CharField("وضعیت پرداخت", max_length=10, choices=PaymentStatus.choices, default=PaymentStatus.UNPAID)
    payment_method = models.CharField("روش پرداخت", max_length=20, choices=PaymentMethod.choices, default=PaymentMethod.ONLINE)
    paid_at = models.DateTimeField("زمان پرداخت", null=True, blank=True)
    stock_restored = models.BooleanField("موجودی بازگردانده شد", default=False, editable=False)

    # --- Customer & shipping ---------------------------------------------
    first_name = models.CharField("نام", max_length=80)
    last_name = models.CharField("نام خانوادگی", max_length=80)
    phone = models.CharField(
        "تلفن همراه", max_length=20,
        validators=[RegexValidator(r"^\+?[0-9\s\-]{7,20}$", "شماره تلفن معتبر نیست.")],
    )
    email = models.EmailField("ایمیل", blank=True)
    country = models.CharField("کشور", max_length=2, default="IR")
    province = models.CharField("استان", max_length=80)
    city = models.CharField("شهر", max_length=80)
    address = models.CharField("آدرس", max_length=255)
    address_line2 = models.CharField("پلاک / واحد", max_length=120, blank=True)
    postal_code = models.CharField("کد پستی", max_length=20, blank=True)
    note = models.TextField("توضیحات مشتری", blank=True)

    # --- Amounts (snapshot at the time of the order) ----------------------
    currency = models.CharField(
        "ارز", max_length=3, default=BASE_CURRENCY, db_index=True,
        choices=[(code, name) for code, (name, _) in CURRENCIES.items()],
    )
    subtotal = models.DecimalField("جمع قیمت اصلی", max_digits=17, decimal_places=3, default=0)
    discount_total = models.DecimalField("مجموع تخفیف", max_digits=17, decimal_places=3, default=0)
    shipping_cost = models.DecimalField("هزینه ارسال", max_digits=15, decimal_places=3, default=0,
                                        validators=[MinValueValidator(Decimal("0"))])
    shipping_method = models.ForeignKey(
        "orders.ShippingMethod", verbose_name="روش ارسال", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="orders",
    )
    shipping_method_name = models.CharField("نام روش ارسال (ثبت زمان سفارش)", max_length=100, blank=True)
    shipping_delivery_time = models.CharField("زمان تقریبی تحویل (ثبت زمان سفارش)", max_length=100, blank=True)
    tracking_number = models.CharField("کد رهگیری مرسوله", max_length=100, blank=True)
    tracking_url = models.URLField("لینک رهگیری مرسوله", max_length=500, blank=True)
    shipped_at = models.DateTimeField("زمان تحویل به شرکت حمل", null=True, blank=True)
    total = models.DecimalField("مبلغ نهایی", max_digits=17, decimal_places=3, default=0)

    # --- Attribution: LAST touch (the visit that led to the order) --------
    source = models.ForeignKey(
        TrafficSource, verbose_name="منبع ورود (آخرین تماس)", null=True, blank=True,
        on_delete=models.PROTECT, related_name="orders",
    )
    channel = models.CharField("کانال (آخرین تماس)", max_length=20, choices=Channel.choices, blank=True, db_index=True)
    source_raw = models.CharField("مقدار خام منبع", max_length=150, blank=True,
                                  help_text="utm_source یا دامنه ارجاع‌دهنده، پیش از تشخیص منبع")
    medium = models.CharField("utm_medium", max_length=150, blank=True)
    campaign = models.CharField("کمپین (utm_campaign)", max_length=150, blank=True, db_index=True)
    term = models.CharField("utm_term", max_length=150, blank=True)
    content = models.CharField("utm_content", max_length=150, blank=True)
    referrer_host = models.CharField("دامنه ارجاع‌دهنده", max_length=150, blank=True)
    landing_page = models.CharField("صفحه فرود", max_length=300, blank=True)
    click_id_type = models.CharField("نوع شناسه کلیک", max_length=20, blank=True)
    click_id = models.CharField("شناسه کلیک", max_length=200, blank=True)

    # --- Attribution: FIRST touch (how the visitor originally found us) ----
    first_source = models.ForeignKey(
        TrafficSource, verbose_name="منبع ورود (اولین تماس)", null=True, blank=True,
        on_delete=models.PROTECT, related_name="first_touch_orders",
    )
    first_channel = models.CharField("کانال (اولین تماس)", max_length=20, choices=Channel.choices, blank=True, db_index=True)
    first_campaign = models.CharField("کمپین (اولین تماس)", max_length=150, blank=True)
    first_landing_page = models.CharField("صفحه فرود (اولین تماس)", max_length=300, blank=True)
    first_touch_at = models.DateTimeField("زمان اولین تماس", null=True, blank=True)

    created_at = models.DateTimeField("ثبت", auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField("آخرین ویرایش", auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "سفارش"
        verbose_name_plural = "سفارش‌ها"

    def __str__(self):
        return self.number

    def save(self, *args, **kwargs):
        if self.pk and self.status == self.Status.SHIPPED and not self.shipped_at:
            self.shipped_at = timezone.now()
            if kwargs.get("update_fields") is not None:
                kwargs["update_fields"] = {*kwargs["update_fields"], "shipped_at"}
        if not self.number:
            self.number = generate_order_number()
        if self.source_id and not self.channel:
            self.channel = self.source.channel
        if self.first_source_id and not self.first_channel:
            self.first_channel = self.first_source.channel
        if self.payment_status == self.PaymentStatus.PAID and not self.paid_at:
            self.paid_at = timezone.now()
        # A status change is not proof of a refund. Keep paid stock reserved until the
        # payment workflow marks it refunded; otherwise a cancelled paid order can be
        # sold twice while the customer still holds the original goods.
        restock_due = bool(
            self.pk
            and self.status in self.EXCLUDED_FROM_REVENUE
            and self.payment_status != self.PaymentStatus.PAID
            and not self.stock_restored
        )
        if restock_due:
            self.stock_restored = True
            if kwargs.get("update_fields") is not None:
                kwargs["update_fields"] = {*kwargs["update_fields"], "stock_restored"}
        with transaction.atomic():
            # Claimed in the database: two stale copies of the order must not both give the stock back.
            restock_now = restock_due and bool(
                type(self).objects.filter(pk=self.pk, stock_restored=False).update(stock_restored=True))
            super().save(*args, **kwargs)
            if restock_now:
                self.restock()

    def restock(self):
        """Give the reserved units of every variant back (cancelled / returned orders)."""
        for item in self.items.exclude(variant__isnull=True):
            ProductVariant.objects.filter(pk=item.variant_id).update(stock=F("stock") + item.quantity)

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}".strip()

    def recalculate_totals(self, save=True):
        items = list(self.items.all())
        original = sum((i.original_unit_price * i.quantity for i in items), Decimal("0"))
        paid = sum((i.unit_price * i.quantity for i in items), Decimal("0"))
        self.subtotal = original
        self.discount_total = original - paid
        self.total = paid + self.shipping_cost
        if save:
            self.save(update_fields=["subtotal", "discount_total", "total", "updated_at"])


# Keep shipping configuration in its focused module while exposing it through orders.models.
from .models_shipping import ShippingMethod, ShippingRate  # noqa: E402,F401


class OrderItem(models.Model):
    """Price/name snapshot of a purchased line, so later catalog edits never rewrite history."""
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(
        Product, verbose_name="محصول", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="order_items",
    )
    variant = models.ForeignKey(
        ProductVariant, verbose_name="ترکیب موجودی", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="order_items",
        help_text="اگر انتخاب شود، موجودی همین ترکیب کم می‌شود.",
    )
    product_name = models.CharField("نام محصول", max_length=255, blank=True)
    sku = models.CharField("SKU", max_length=64, blank=True)
    size_name = models.CharField("سایز", max_length=20, blank=True)
    color_name = models.CharField("رنگ", max_length=50, blank=True)
    unit_price = models.DecimalField("قیمت واحد پرداختی", max_digits=15, decimal_places=3, blank=True, null=True)
    original_unit_price = models.DecimalField("قیمت واحد اصلی", max_digits=15, decimal_places=3, blank=True, null=True)
    quantity = models.PositiveSmallIntegerField("تعداد", default=1, validators=[MinValueValidator(1)])

    @property
    def localized_size_name(self):
        """Size in the active language (the snapshot name when the size no longer exists)."""
        size = self.variant.size if self.variant_id and self.variant.size_id else None
        return size.localized_name if size and size.name == self.size_name else self.size_name

    @property
    def localized_color_name(self):
        color = self.variant.color if self.variant_id and self.variant.color_id else None
        return color.localized_name if color and color.name == self.color_name else self.color_name

    class Meta:
        verbose_name = "آیتم سفارش"
        verbose_name_plural = "آیتم‌های سفارش"

    def __str__(self):
        return f"{self.product_name} x{self.quantity}"

    def clean(self):
        if self._state.adding and self.variant_id and self.variant.stock < self.quantity:
            raise ValidationError({"quantity": f"موجودی «{self.variant}» فقط {self.variant.stock} عدد است."})
        product = self.product or (self.variant.product if self.variant_id else None)
        order = getattr(self, "order", None)
        currency = order.currency if order else BASE_CURRENCY
        if product and self.unit_price is None and product.price_in(currency) is None:
            raise ValidationError("این محصول در ارز سفارش قیمت ندارد؛ قیمت واحد را دستی وارد کنید.")

    def save(self, *args, **kwargs):
        # Manual (admin) orders: fill the snapshot from the chosen variant/product.
        if self.variant_id:
            v = self.variant
            self.product_id = self.product_id or v.product_id
            self.size_name = self.size_name or (v.size.name if v.size_id else "")
            self.color_name = self.color_name or (v.color.name if v.color_id else "")
            self.sku = self.sku or (v.sku or "")
        if self.product_id:
            p = self.product
            self.product_name = self.product_name or p.name
            self.sku = self.sku or (p.sku or "")
            if self.unit_price is None or self.original_unit_price is None:
                prices = p.price_in(self.order.currency)
                if prices is None and self.unit_price is None:
                    raise ValidationError("این محصول در ارز سفارش قیمت ندارد.")
                if prices is not None:
                    if self.original_unit_price is None:
                        self.original_unit_price = prices[0]
                    if self.unit_price is None:
                        self.unit_price = prices[1]
        if self.unit_price is None:
            self.unit_price = Decimal("0")
        if self.original_unit_price is None:
            self.original_unit_price = self.unit_price

        # A new line on a manually entered order reserves stock right away.
        # (Website orders reserve in services.create_order, which uses bulk_create.)
        reserve = self._state.adding and self.variant_id and self.order.created_via == Order.CreatedVia.ADMIN
        with transaction.atomic():
            if reserve:
                updated = ProductVariant.objects.filter(pk=self.variant_id, stock__gte=self.quantity)\
                    .update(stock=F("stock") - self.quantity)
                if not updated:
                    raise ValidationError(f"موجودی «{self.variant}» کافی نیست.")
            super().save(*args, **kwargs)

    @property
    def line_total(self):
        return (self.unit_price or 0) * self.quantity
