from django.core.exceptions import ValidationError
from django.db import models, transaction

from .paths import LANGS, LoopError, follow, is_external, normalize, split_lang

PRIVATE = ("/panel/", "/admin/", "/static/", "/media/", "/payments/", "/api/", "/i18n/")


def rules_for(keys, exclude=None):
    qs = Redirect.objects.filter(old_path__in=keys, is_active=True)
    if exclude:
        qs = qs.exclude(pk=exclude)
    return {r[0]: r[1:] for r in qs.values_list("old_path", "new_path", "status_code", "pk")}


class Redirect(models.Model):
    class Status(models.IntegerChoices):
        PERMANENT = 301, "دائمی (301)"
        TEMPORARY = 302, "موقت (302)"

    old_path = models.CharField(
        "آدرس قدیمی", max_length=500, unique=True,
        help_text="مثل /fa/product/love-tracksuit/ — بدون پیشوند زبان (/product/...) برای هر سه زبان اعمال می‌شود.",
    )
    new_path = models.CharField(
        "آدرس جدید", max_length=500,
        help_text="آدرس داخلی (/product/new-name/) یا آدرس کامل سایت دیگر (https://...).",
    )
    status_code = models.PositiveSmallIntegerField("نوع ریدایرکت", choices=Status.choices, default=Status.PERMANENT)
    is_active = models.BooleanField("فعال", default=True)
    automatic = models.BooleanField("خودکار", default=False, editable=False)
    hits = models.PositiveIntegerField("تعداد استفاده", default=0, editable=False)
    created_at = models.DateTimeField("ایجاد", auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name = "ریدایرکت"
        verbose_name_plural = "ریدایرکت‌ها"

    def __str__(self):
        return f"{self.old_path} → {self.new_path}"

    def clean(self):
        errors = {}
        for name in ("old_path", "new_path"):
            try:
                setattr(self, name, normalize(getattr(self, name)))
            except ValueError:
                if getattr(self, name):
                    errors[name] = "آدرس معتبر نیست."
        if errors or not (self.old_path and self.new_path):
            raise ValidationError(errors)
        if is_external(self.old_path):
            raise ValidationError({"old_path": "آدرس قدیمی باید از همین سایت باشد."})
        bare = split_lang(self.old_path)[1]
        if bare == "/" or bare.startswith(PRIVATE):
            raise ValidationError({"old_path": "برای صفحهٔ اصلی و بخش‌های داخلی سایت نمی‌توان ریدایرکت ساخت."})
        if self.is_active and self.makes_loop():
            raise ValidationError({"new_path": "این ریدایرکت حلقه می‌سازد (آدرس جدید دوباره به آدرس قدیمی برمی‌گردد)."})

    def makes_loop(self):
        def fetch(keys):
            found = rules_for(keys, exclude=self.pk)
            if self.old_path in keys:
                found[self.old_path] = (self.new_path, self.status_code, 0)
            return found

        lang, path = split_lang(self.old_path)
        path, _, query = path.partition("?")
        try:
            for code in ([lang] if lang else LANGS):
                follow(code, path, query, fetch)
        except LoopError:
            return True
        return False

    @transaction.atomic
    def save(self, *args, **kwargs):
        self.old_path, self.new_path = normalize(self.old_path), normalize(self.new_path)
        if self.is_active:
            # no chains in the table: point straight at the final address, and move older rules along
            seen = {self.old_path}
            while (hop := rules_for([self.new_path], exclude=self.pk).get(self.new_path)) and hop[0] not in seen:
                seen.add(self.new_path)
                self.new_path = hop[0]
        super().save(*args, **kwargs)
        if self.is_active:
            Redirect.objects.filter(new_path=self.old_path).exclude(pk=self.pk).exclude(old_path=self.new_path) \
                .update(new_path=self.new_path)
        NotFound.objects.filter(path__in=[self.old_path] if split_lang(self.old_path)[0]
                                else [f"/{c}{self.old_path}" for c in LANGS]).delete()


class NotFound(models.Model):
    """An address visitors asked for that does not exist. No IP or visitor data is stored."""
    path = models.CharField("آدرس پیدانشده", max_length=500, unique=True)
    hits = models.PositiveIntegerField("دفعات", default=1)
    referrer = models.CharField("آخرین صفحهٔ ارجاع‌دهنده", max_length=500, blank=True)
    last_seen = models.DateTimeField("آخرین بازدید", auto_now=True)

    class Meta:
        ordering = ["-hits", "-last_seen"]
        verbose_name = "خطای 404"
        verbose_name_plural = "خطاهای 404"

    def __str__(self):
        return self.path
