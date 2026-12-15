"""Configurable, multilingual shipping methods and explicit per-currency rates."""
from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q

from shop.currency import CURRENCIES, fits_precision


LANGUAGE_CHOICES = (("fa", "فارسی"), ("en", "English"), ("ar", "العربية"))


class ShippingMethod(models.Model):
    """A checkout option; labels are editable in the panel and prices never use FX conversion."""
    name = models.CharField("نام روش ارسال", max_length=100)
    name_en = models.CharField("نام روش ارسال (انگلیسی)", max_length=100, blank=True)
    name_ar = models.CharField("نام روش ارسال (عربی)", max_length=100, blank=True)
    description = models.CharField("توضیحات", max_length=240, blank=True)
    description_en = models.CharField("توضیحات (انگلیسی)", max_length=240, blank=True)
    description_ar = models.CharField("توضیحات (عربی)", max_length=240, blank=True)
    delivery_time = models.CharField("زمان تقریبی تحویل", max_length=100, blank=True)
    delivery_time_en = models.CharField("زمان تحویل (انگلیسی)", max_length=100, blank=True)
    delivery_time_ar = models.CharField("زمان تحویل (عربی)", max_length=100, blank=True)
    enabled_languages = models.JSONField("زبان‌های فعال", default=list,
                                         help_text="روش ارسال فقط در زبان‌های انتخاب‌شده نمایش داده می‌شود.")
    countries = models.CharField("کشورهای مجاز", max_length=500, blank=True,
                                 help_text="کدهای ISO دوحرفی جداشده با ویرگول، مانند IR,OM,AE؛ خالی یعنی همهٔ کشورها.")
    is_active = models.BooleanField("فعال", default=True)
    order = models.PositiveSmallIntegerField("ترتیب نمایش", default=0)
    created_at = models.DateTimeField("ایجاد", auto_now_add=True)
    updated_at = models.DateTimeField("ویرایش", auto_now=True)

    class Meta:
        ordering = ("order", "id")
        verbose_name = "روش ارسال"
        verbose_name_plural = "روش‌های ارسال"

    def __str__(self):
        return self.name

    def translated(self, field, language):
        lang = (language or "fa").split("-")[0]
        return getattr(self, f"{field}_{lang}", "") or getattr(self, field)

    def for_country(self, country):
        zones = {code.strip().upper() for code in self.countries.split(",") if code.strip()}
        country = (country or "").strip().upper()
        return not zones or not country or country in zones

    def quote(self, currency, subtotal):
        rate = next((rate for rate in self.rates.all() if rate.currency == currency and rate.is_active), None)
        if rate is None:
            return None
        return Decimal("0") if rate.free_shipping_over is not None and subtotal >= rate.free_shipping_over else rate.price

    def eligible(self, language, currency, country=""):
        language = (language or "fa").split("-")[0]
        return (self.is_active and language in (self.enabled_languages or []) and self.for_country(country)
                and any(rate.currency == currency and rate.is_active for rate in self.rates.all()))

    def clean(self):
        super().clean()
        for code in (part.strip() for part in self.countries.split(",")):
            if code and (len(code) != 2 or not code.isalpha()):
                from django.core.exceptions import ValidationError
                raise ValidationError({"countries": "کد کشور باید دوحرفی باشد و با ویرگول جدا شود."})
        unknown = set(self.enabled_languages or []) - {code for code, _ in LANGUAGE_CHOICES}
        if unknown:
            from django.core.exceptions import ValidationError
            raise ValidationError({"enabled_languages": "یک یا چند زبان پشتیبانی‌نشده انتخاب شده است."})


class ShippingRate(models.Model):
    method = models.ForeignKey(ShippingMethod, on_delete=models.CASCADE, related_name="rates", verbose_name="روش ارسال")
    currency = models.CharField("ارز", max_length=3, choices=[(c, name[0]) for c, name in CURRENCIES.items()])
    price = models.DecimalField("هزینه ارسال", max_digits=15, decimal_places=3, default=0,
                                validators=[MinValueValidator(Decimal("0"))])
    free_shipping_over = models.DecimalField("ارسال رایگان از مبلغ سبد", max_digits=15, decimal_places=3,
                                             null=True, blank=True, validators=[MinValueValidator(Decimal("0"))],
                                             help_text="اختیاری؛ خالی یعنی ارسال رایگان نداریم.")
    is_active = models.BooleanField("فعال", default=True)

    class Meta:
        ordering = ("currency",)
        constraints = [models.UniqueConstraint(fields=("method", "currency"), name="orders_shiprate_method_currency_uniq")]
        verbose_name = "نرخ ارسال"
        verbose_name_plural = "نرخ‌های ارسال"

    def __str__(self):
        return f"{self.method} · {self.currency}"

    def clean(self):
        super().clean()
        for field_name in ("price", "free_shipping_over"):
            value = getattr(self, field_name)
            if value is not None and self.currency in CURRENCIES and not fits_precision(value, self.currency):
                from django.core.exceptions import ValidationError
                raise ValidationError({field_name: "تعداد رقم اعشار برای این ارز بیش از حد مجاز است."})
