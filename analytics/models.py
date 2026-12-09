from django.db import models


class PageView(models.Model):
    """One human page view of the public site. No IP address and no personal data is stored:
    the visitor is an irreversible hash of the session key."""

    class Device(models.TextChoices):
        DESKTOP = "desktop", "کامپیوتر"
        MOBILE = "mobile", "موبایل"
        TABLET = "tablet", "تبلت"

    created_at = models.DateTimeField("زمان", auto_now_add=True, db_index=True)
    path = models.CharField("آدرس", max_length=300)
    language = models.CharField("زبان", max_length=5, blank=True)
    visitor = models.CharField("بازدیدکننده", max_length=16, db_index=True)
    device = models.CharField("دستگاه", max_length=10, choices=Device.choices, default=Device.DESKTOP)
    browser = models.CharField("مرورگر", max_length=20, blank=True)
    referrer_host = models.CharField("سایت ارجاع‌دهنده", max_length=150, blank=True)
    utm_source = models.CharField("utm_source", max_length=100, blank=True)

    class Meta:
        verbose_name = "بازدید صفحه"
        verbose_name_plural = "بازدیدهای صفحه"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["created_at", "visitor"])]

    def __str__(self):
        return f"{self.path} ({self.created_at:%Y-%m-%d %H:%M})"
