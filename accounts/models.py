from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models, transaction
from django.db.models import Q

PHONE_VALIDATOR = RegexValidator(r"^\+?[0-9\s\-]{7,20}$", "شماره تلفن معتبر نیست.")


class Profile(models.Model):
    """Extra data of a customer account: phone number and e-mail preferences."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, verbose_name="کاربر", on_delete=models.CASCADE, related_name="profile",
    )
    phone = models.CharField("تلفن همراه", max_length=20, blank=True, validators=[PHONE_VALIDATOR])
    email_order_updates = models.BooleanField("اطلاع‌رسانی وضعیت سفارش", default=True)
    email_promotions = models.BooleanField("پیشنهادها و تخفیف‌ها", default=False)
    email_newsletter = models.BooleanField("خبرنامه", default=False)
    created_at = models.DateTimeField("ایجاد", auto_now_add=True)
    updated_at = models.DateTimeField("آخرین ویرایش", auto_now=True)

    class Meta:
        verbose_name = "پروفایل"
        verbose_name_plural = "پروفایل‌ها"

    def __str__(self):
        return f"{self.user}"

    @classmethod
    def for_user(cls, user):
        """The user's profile; accounts created before this model existed get one on first use."""
        profile, _created = cls.objects.get_or_create(user=user)
        return profile


class Address(models.Model):
    """An entry of a customer's address book. Exactly one of a user's addresses is the default."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="کاربر", on_delete=models.CASCADE, related_name="addresses",
    )
    label = models.CharField("عنوان", max_length=40, help_text="مثلاً خانه یا محل کار")
    full_name = models.CharField("نام گیرنده", max_length=160)
    phone = models.CharField("تلفن همراه", max_length=20, validators=[PHONE_VALIDATOR])
    country = models.CharField("کشور", max_length=2, default="IR")
    province = models.CharField("استان", max_length=80)
    city = models.CharField("شهر", max_length=80)
    address = models.CharField("آدرس", max_length=255)
    address_line2 = models.CharField("پلاک / واحد", max_length=120, blank=True)
    postal_code = models.CharField("کد پستی", max_length=20, blank=True)
    is_default = models.BooleanField("پیش‌فرض", default=False)
    created_at = models.DateTimeField("ایجاد", auto_now_add=True)

    class Meta:
        ordering = ["-is_default", "-created_at", "-pk"]
        verbose_name = "آدرس"
        verbose_name_plural = "آدرس‌ها"
        constraints = [
            models.UniqueConstraint(
                fields=["user"], condition=Q(is_default=True), name="accounts_one_default_address_per_user",
            ),
        ]

    def __str__(self):
        return f"{self.label} - {self.city}"

    def save(self, *args, **kwargs):
        with transaction.atomic():
            if self._state.adding and not Address.objects.filter(user_id=self.user_id).exists():
                self.is_default = True  # the first address is always the default
            if self.is_default:
                Address.objects.filter(user_id=self.user_id, is_default=True).exclude(pk=self.pk).update(is_default=False)
            super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        was_default, user_id = self.is_default, self.user_id
        with transaction.atomic():
            result = super().delete(*args, **kwargs)
            if was_default:
                successor = Address.objects.filter(user_id=user_id).first()
                if successor is not None:
                    successor.is_default = True
                    successor.save()
        return result

    @property
    def street(self):
        """Street line with the unit appended: '12 Main St, Unit 4'."""
        return f"{self.address}, {self.address_line2}" if self.address_line2 else self.address

class LoginEvent(models.Model):
    """One login attempt on any login form (see accounts/throttle.py)."""
    identifier = models.CharField("نام کاربری / ایمیل", max_length=254)
    ip = models.GenericIPAddressField("IP", null=True, blank=True)
    success = models.BooleanField("موفق", default=False)
    path = models.CharField("صفحهٔ ورود", max_length=200, blank=True)
    created_at = models.DateTimeField("زمان", auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name = "رویداد ورود"
        verbose_name_plural = "رویدادهای ورود"
        indexes = [
            models.Index(fields=["identifier", "created_at"], name="login_identifier_idx"),
            models.Index(fields=["ip", "created_at"], name="login_ip_idx"),
        ]

    def __str__(self):
        return f"{self.identifier} - {self.ip}"
