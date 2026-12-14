import secrets
import time

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils.translation import get_language

from orders.models import Order
from shop.currency import BASE_CURRENCY

from .fields import EncryptedCharField
from .providers import CREDENTIAL_FIELDS, PROVIDER_CHOICES, PROVIDERS


class PaymentSettings(models.Model):
    """Single row (pk=1): how customers settle their orders."""
    class Mode(models.TextChoices):
        ONLINE = "online", "اتصال مستقیم به درگاه پرداخت (فقط آنلاین)"
        COD = "cod", "پرداخت پس از تحویل (در محل)"
        BOTH = "both", "هر دو؛ انتخاب با مشتری"

    mode = models.CharField("نوع تسویه", max_length=10, choices=Mode.choices, default=Mode.BOTH)
    card_to_card_enabled = models.BooleanField(
        "کارت به کارت هم فعال باشد", default=True,
        help_text="فقط در حالت «هر دو» اثر دارد.")
    cod_for_foreign_currency = models.BooleanField(
        "برای ارزهای غیر تومان، پرداخت در محل مجاز باشد", default=True,
        help_text="درگاه‌های ایرانی فقط تومان/ریال می‌گیرند. این گزینه در حالت «فقط آنلاین» اثر دارد؛ "
                  "اگر خاموش باشد مشتریان با ارز دیگر نمی‌توانند سفارش دهند.")
    callback_base_url = models.URLField(
        "آدرس سایت برای بازگشت از بانک", blank=True,
        help_text="مثل https://example.com (دامنه‌ای که در درگاه ثبت کرده‌اید). خالی = دامنهٔ همان درخواست.")

    class Meta:
        verbose_name = "تنظیمات تسویه"
        verbose_name_plural = "تنظیمات تسویه"

    def __str__(self):
        return "تنظیمات تسویه"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def options(self, currency):
        """(allowed Order.PaymentMethod values, usable gateways) for an order in `currency`."""
        method = Order.PaymentMethod
        gateways = []
        if self.mode != self.Mode.COD and currency == BASE_CURRENCY:
            gateways = [g for g in PaymentGateway.objects.filter(is_active=True) if g.is_configured]
        if self.mode == self.Mode.COD:
            return [method.COD], gateways
        if self.mode == self.Mode.ONLINE:
            if gateways:
                return [method.ONLINE], gateways
            if currency != BASE_CURRENCY and self.cod_for_foreign_currency:
                return [method.COD], gateways
            return [], gateways
        methods = ([method.ONLINE] if gateways else []) + [method.COD]
        if self.card_to_card_enabled:
            methods.append(method.CARD_TO_CARD)
        return methods, gateways


class PaymentGateway(models.Model):
    provider = models.CharField(
        "درگاه", max_length=20, choices=PROVIDER_CHOICES,
        help_text="فیلدهای لازم: زرین‌پال و زیبال: مرچنت کد. آقای پرداخت: پین (در مرچنت کد). "
                  "وندار، پی‌پینگ و نکست‌پی: کلید API. سامان: شماره ترمینال. ملت: ترمینال، نام کاربری و رمز.")
    title = models.CharField("عنوان نمایشی (فارسی)", max_length=80, blank=True, help_text="خالی = نام درگاه")
    title_en = models.CharField("عنوان نمایشی (English)", max_length=80, blank=True)
    title_ar = models.CharField("عنوان نمایشی (العربية)", max_length=80, blank=True)
    is_active = models.BooleanField("فعال", default=False)
    sandbox = models.BooleanField(
        "حالت آزمایشی (Sandbox)", default=False,
        help_text="فقط زرین‌پال، زیبال و آقای پرداخت. پول واقعی جابه‌جا نمی‌شود ولی سفارش «پرداخت شده» ثبت می‌شود؛ "
                  "روی سایت واقعی خاموش باشد.")
    order = models.PositiveSmallIntegerField("ترتیب", default=0, help_text="اولین درگاه فعال پیش‌فرض است.")
    merchant_id = EncryptedCharField("مرچنت کد / کد پذیرنده / پین", max_length=200, blank=True)
    api_key = EncryptedCharField("کلید API / توکن", max_length=1000, blank=True)
    terminal_id = EncryptedCharField("شماره ترمینال", max_length=50, blank=True)
    username = EncryptedCharField("نام کاربری", max_length=100, blank=True)
    password = EncryptedCharField("رمز عبور", max_length=200, blank=True)

    class Meta:
        ordering = ["order", "id"]
        verbose_name = "درگاه پرداخت"
        verbose_name_plural = "درگاه‌های پرداخت"

    def __str__(self):
        return self.title or self.get_provider_display()

    @property
    def display_name(self):
        return str(self)

    @property
    def customer_name(self):
        lang = (get_language() or "fa")[:2]
        cls = PROVIDERS.get(self.provider)
        if lang == "fa":
            return str(self)
        return getattr(self, f"title_{lang}", "") or self.title_en or (cls.name_en if cls else str(self))

    @property
    def credentials(self):
        return {name: getattr(self, name) for name in CREDENTIAL_FIELDS}

    def missing_fields(self):
        cls = PROVIDERS.get(self.provider)
        if cls is None:
            return []
        if self.sandbox and cls.supports_sandbox:
            return []
        return [name for name in cls.required if not getattr(self, name).strip()]

    @property
    def sandbox_blocked(self):
        """Sandbox "payments" move no money, so they are refused unless the server explicitly allows them."""
        return self.sandbox and not settings.PAYMENT_SANDBOX_ALLOWED

    @property
    def is_configured(self):
        return self.provider in PROVIDERS and not self.sandbox_blocked and not self.missing_fields()

    def build(self, sandbox=None, provider=None):
        cls = PROVIDERS[provider or self.provider]
        return cls(self.credentials, sandbox=self.sandbox if sandbox is None else sandbox)

    def clean(self):
        cls = PROVIDERS.get(self.provider)
        if cls is None:
            return
        errors = {}
        if self.sandbox and not cls.supports_sandbox:
            errors["sandbox"] = "این درگاه حالت آزمایشی ندارد."
        elif self.is_active and self.sandbox_blocked:
            errors["sandbox"] = ("حالت آزمایشی روی سایت واقعی مجاز نیست؛ آن را خاموش کنید "
                                 "(روی سرور تست: PAYMENT_SANDBOX_ALLOWED=True).")
        if self.is_active:
            for name in self.missing_fields():
                errors[name] = "برای فعال‌کردن این درگاه، این فیلد لازم است."
        if self.provider == "sep" and self.terminal_id and not self.terminal_id.strip().isdigit():
            errors["terminal_id"] = "شماره ترمینال سامان فقط عدد است."
        if errors:
            raise ValidationError(errors)


def make_key():
    return secrets.token_urlsafe(24)


class PaymentTransaction(models.Model):
    """One attempt to pay an order through a gateway."""
    class Status(models.TextChoices):
        PENDING = "pending", "در حال ایجاد"
        REDIRECTED = "processing", "ارسال به بانک"
        VERIFYING = "verifying", "در حال بررسی"
        UNKNOWN = "unknown", "نامشخص (نیاز به بررسی)"
        PAID = "paid", "موفق"
        FAILED = "failed", "ناموفق"

    order = models.ForeignKey(Order, verbose_name="سفارش", on_delete=models.CASCADE, related_name="transactions")
    gateway = models.ForeignKey(PaymentGateway, verbose_name="درگاه", on_delete=models.PROTECT,
                                related_name="transactions")
    provider = models.CharField("نوع درگاه", max_length=20, choices=PROVIDER_CHOICES)
    sandbox = models.BooleanField("آزمایشی", default=False)
    key = models.CharField("شناسه بازگشت", max_length=40, unique=True, default=make_key, editable=False)
    numeric_id = models.BigIntegerField("شماره درخواست", unique=True, editable=False)
    amount = models.PositiveBigIntegerField("مبلغ (تومان)")
    language = models.CharField("زبان", max_length=5, default="fa")
    status = models.CharField("وضعیت", max_length=12, choices=Status.choices, default=Status.PENDING, db_index=True)
    authority = models.CharField("کد ارجاع درگاه", max_length=1000, blank=True)
    ref_id = models.CharField("شماره پیگیری", max_length=200, blank=True)
    card_pan = models.CharField("شماره کارت", max_length=40, blank=True)
    message = models.TextField("پیام / خطا", blank=True)
    admin_note = models.TextField("یادداشت مدیر", blank=True)
    callback_data = models.JSONField("داده‌های بازگشتی", default=dict, blank=True)
    created_at = models.DateTimeField("ایجاد", auto_now_add=True)
    updated_at = models.DateTimeField("آخرین تغییر", auto_now=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name = "تراکنش"
        verbose_name_plural = "تراکنش‌ها"
        constraints = [
            # A bank reference can pay for one order only (replay protection).
            models.UniqueConstraint(fields=["provider", "ref_id"], name="uniq_paid_reference",
                                    condition=Q(status="paid", sandbox=False) & ~Q(ref_id="")),
        ]

    def __str__(self):
        return f"{self.order.number} - {self.get_provider_display()} - {self.get_status_display()}"

    @property
    def order_number(self):
        return self.order.number

    def save(self, *args, **kwargs):
        if self.numeric_id is None:
            # Time based, so a restored or rebuilt database does not reuse numbers the bank has seen.
            self.numeric_id = secrets.randbelow(1000) + 1000 * int(time.time() * 1000)
        super().save(*args, **kwargs)
