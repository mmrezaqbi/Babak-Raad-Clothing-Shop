from django.db import models


class SyncNonce(models.Model):
    """هر درخواست امضاشده فقط یک بار پذیرفته می‌شود (جلوگیری از Replay)."""
    nonce = models.CharField(max_length=32, unique=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)


class SyncLog(models.Model):
    created_at = models.DateTimeField("زمان", auto_now_add=True)
    ip_address = models.GenericIPAddressField("آدرس IP", null=True, blank=True)
    dry_run = models.BooleanField("آزمایشی", default=False)
    received = models.PositiveIntegerField("دریافتی", default=0)
    updated = models.PositiveIntegerField("به‌روز شده", default=0)
    created = models.PositiveIntegerField("ترکیب ساخته‌شده", default=0)
    unmatched = models.PositiveIntegerField("پیدا نشده", default=0)
    details = models.JSONField("جزئیات", default=dict, blank=True)

    class Meta:
        ordering = ["-id"]
        verbose_name = "گزارش همگام‌سازی انبار"
        verbose_name_plural = "گزارش‌های همگام‌سازی انبار"

    def __str__(self):
        return f"#{self.pk} - {self.updated} به‌روزرسانی"
