import re
from string import Formatter

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from payments.fields import EncryptedCharField

from .client import MelipayamakClient
from .phone import normalize_mobile

PLACEHOLDERS = {
    "name": "نام مشتری", "full_name": "نام و نام خانوادگی", "number": "شمارهٔ سفارش", "total": "مبلغ نهایی",
    "tracking": "کد رهگیری", "tracking_url": "لینک رهگیری", "phone": "موبایل مشتری", "city": "شهر", "site": "نام سایت",
}


class SmsSettings(models.Model):
    """Single row (pk=1): the connection to the Melipayamak panel."""
    enabled = models.BooleanField("ارسال پیامک فعال باشد", default=False)
    username = models.CharField("نام کاربری پنل ملی‌پیامک", max_length=100, blank=True)
    password = EncryptedCharField("رمز عبور پنل (یا کلید وب‌سرویس)", max_length=200, blank=True)
    sender = models.CharField("شمارهٔ خط ارسال", max_length=20, blank=True,
                              help_text="شمارهٔ اختصاصی یا اشتراکی شما در ملی‌پیامک، مثل 3000... یا 5000...")
    admin_phone = models.CharField("موبایل مدیر برای اعلان سفارش جدید", max_length=20, blank=True,
                                   help_text="خالی = اعلانی برای مدیر ارسال نمی‌شود.")

    class Meta:
        verbose_name = "تنظیمات پیامک"
        verbose_name_plural = "تنظیمات پیامک"

    def __str__(self):
        return "تنظیمات پیامک"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    @property
    def is_configured(self):
        return bool(self.username.strip() and self.password.strip() and self.sender.strip())

    @property
    def is_ready(self):
        return self.enabled and self.is_configured

    def client(self):
        return MelipayamakClient(self.username.strip(), self.password.strip(), self.sender.strip())

    def clean(self):
        errors = {}
        if self.admin_phone and not normalize_mobile(self.admin_phone):
            errors["admin_phone"] = "شمارهٔ موبایل معتبر نیست (مثل 09123456789)."
        if self.enabled:
            for name in ("username", "password", "sender"):
                if not str(getattr(self, name)).strip():
                    errors[name] = "برای فعال‌کردن ارسال پیامک، این فیلد لازم است."
        if errors:
            raise ValidationError(errors)


class SmsTemplate(models.Model):
    class Event(models.TextChoices):
        ORDER_PLACED = "order_placed", "ثبت سفارش"
        ORDER_PAID = "order_paid", "پرداخت موفق"
        ORDER_PROCESSING = "order_processing", "در حال پردازش"
        ORDER_SHIPPED = "order_shipped", "ارسال سفارش"
        ORDER_DELIVERED = "order_delivered", "تحویل سفارش"
        ORDER_CANCELLED = "order_cancelled", "لغو سفارش"
        ADMIN_NEW_ORDER = "admin_new_order", "اعلان سفارش جدید به مدیر"

    event = models.CharField("رویداد", max_length=30, choices=Event.choices, unique=True)
    is_active = models.BooleanField("فعال", default=True)
    text = models.TextField(
        "متن پیامک", max_length=500,
        help_text="متغیرها: " + "، ".join("{%s} = %s" % item for item in PLACEHOLDERS.items()))
    body_id = models.CharField(
        "کد قالب (bodyId) خط خدماتی", max_length=20, blank=True,
        help_text="فقط برای خط خدماتی اشتراکی. اگر پر شود، فقط مقدار متغیرها به ترتیب ظاهرشدن در متن بالا ارسال می‌شود "
                  "و متن همان قالب باید در پنل ملی‌پیامک تأیید شده باشد. خالی = ارسال معمولی از خط شما.")

    class Meta:
        ordering = ["id"]
        verbose_name = "قالب پیامک"
        verbose_name_plural = "قالب‌های پیامک"

    def __str__(self):
        return self.get_event_display()

    @property
    def short_text(self):
        return self.text if len(self.text) <= 60 else self.text[:57] + "…"

    def clean(self):
        try:
            parsed = list(Formatter().parse(self.text))
        except ValueError:
            raise ValidationError({"text": "آکولادها درست بسته نشده‌اند؛ متغیر را مثل {number} بنویسید."})
        for _literal, field, spec, conv in parsed:
            if field is None:
                continue
            if field not in PLACEHOLDERS or spec or conv:
                raise ValidationError({"text": f"متغیر «{{{field}}}» مجاز نیست. متغیرهای مجاز: "
                                               + " ".join("{%s}" % k for k in PLACEHOLDERS)})

    def render(self, values):
        """(full text, ';'-separated variables for a shared-line template) for a dict of placeholder values."""
        values = {k: str(values.get(k, "")) for k in PLACEHOLDERS}
        text = re.sub(r"[ \t]{2,}", " ", self.text.format_map(values)).strip()
        order = [f for _, f, _, _ in Formatter().parse(self.text) if f]
        variables = ";".join(values[f].replace(";", " ") for f in order)
        return text, variables


class SmsMessage(models.Model):
    class Kind(models.TextChoices):
        EVENT = "event", "خودکار (رویداد سفارش)"
        MANUAL = "manual", "دستی"

    class Status(models.TextChoices):
        QUEUED = "queued", "در صف ارسال"
        SENDING = "sending", "در حال ارسال"
        SENT = "sent", "ارسال شد"
        FAILED = "failed", "ناموفق"
        SKIPPED = "skipped", "ارسال نشد"

    to = models.CharField("گیرنده", max_length=20)
    text = models.TextField("متن")
    kind = models.CharField("نوع", max_length=10, choices=Kind.choices, default=Kind.EVENT)
    event = models.CharField("رویداد", max_length=30, choices=SmsTemplate.Event.choices, blank=True)
    status = models.CharField("وضعیت", max_length=10, choices=Status.choices, default=Status.QUEUED, db_index=True)
    body_id = models.CharField("کد قالب", max_length=20, blank=True)
    variables = models.TextField("متغیرهای قالب", blank=True)
    provider_id = models.CharField("شناسهٔ پیگیری ملی‌پیامک", max_length=40, blank=True)
    error = models.CharField("خطا", max_length=300, blank=True)
    order = models.ForeignKey("orders.Order", verbose_name="سفارش", null=True, blank=True,
                              on_delete=models.SET_NULL, related_name="sms_messages")
    sent_by = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name="ارسال‌کننده", null=True, blank=True,
                                on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField("ثبت", default=timezone.now, db_index=True)
    sent_at = models.DateTimeField("زمان ارسال", null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name = "پیامک"
        verbose_name_plural = "گزارش پیامک‌ها"

    def __str__(self):
        return f"{self.to} - {self.get_status_display()}"
