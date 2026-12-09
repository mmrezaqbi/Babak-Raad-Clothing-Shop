"""Editable site structure: brand, header menu, footer, social links, announcements."""
from django.core.cache import cache
from django.core.validators import RegexValidator
from django.db import models
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver
from django.urls import NoReverseMatch, reverse
from django.utils.translation import get_language, override

LANGS = ("fa", "en", "ar")
LANG_LABELS = {"fa": "فارسی", "en": "English", "ar": "العربية"}


def pick(obj, base, lang=None):
    """Value of base_<lang>, falling back to the other languages when it is empty."""
    lang = (lang or get_language() or "fa")[:2]
    for code in (lang, "fa", "en", "ar"):
        value = getattr(obj, f"{base}_{code}", "")
        if value:
            return value
    return ""


def i18n(base):
    return property(lambda self: pick(self, base))


def trio(label, field=models.CharField, **kw):
    """Three fields (fa / en / ar) for one piece of text."""
    kw.setdefault("blank", True)
    if field is models.CharField:
        kw.setdefault("max_length", 200)
    return tuple(field(f"{label} ({LANG_LABELS[c]})", **kw) for c in LANGS)


class SiteSettings(models.Model):
    """Single row (pk=1) with everything global about the site."""
    # Brand
    site_name_fa, site_name_en, site_name_ar = trio("نام سایت", max_length=120)
    tagline_fa, tagline_en, tagline_ar = trio("شعار", max_length=200)
    logo = models.ImageField("لوگو", upload_to="site/", null=True, blank=True)
    show_logo_text = models.BooleanField("نمایش نام سایت کنار لوگو", default=True)
    logo_height = models.PositiveSmallIntegerField("ارتفاع لوگو (پیکسل)", default=44)
    favicon = models.ImageField("فاویکون", upload_to="site/", null=True, blank=True)
    accent_color = models.CharField("رنگ اصلی سایت", max_length=7, blank=True,
                                    help_text="مثل #C9A45C. خالی = رنگ پیش‌فرض قالب")

    # SEO defaults
    home_seo_title_fa, home_seo_title_en, home_seo_title_ar = trio(
        "عنوان سئوی صفحهٔ اصلی", max_length=70,
        help_text="عنوانی که در تب مرورگر و نتایج گوگل برای صفحهٔ اصلی نمایش داده می‌شود. خالی = نام سایت.")
    default_meta_description_fa, default_meta_description_en, default_meta_description_ar = trio(
        "توضیح متای پیش‌فرض", field=models.TextField)
    og_image = models.ImageField("تصویر پیش‌فرض اشتراک‌گذاری", upload_to="site/", null=True, blank=True)
    google_site_verification = models.CharField(
        "کد تأیید مالکیت گوگل (Search Console)", max_length=120, blank=True,
        help_text="فقط مقدار content از تگ google-site-verification؛ نه کل تگ.")
    bing_site_verification = models.CharField(
        "کد تأیید مالکیت بینگ", max_length=120, blank=True,
        help_text="فقط مقدار content از تگ msvalidate.01؛ نه کل تگ.")
    head_code = models.TextField("کد داخل <head>", blank=True,
                                 help_text="مثلاً Google Analytics یا تأیید مالکیت. HTML خام و بدون فیلتر.")
    body_end_code = models.TextField("کد انتهای <body>", blank=True, help_text="HTML خام و بدون فیلتر.")

    # Contact
    phone = models.CharField("تلفن", max_length=40, blank=True)
    email = models.EmailField("ایمیل", blank=True)
    address_fa, address_en, address_ar = trio("آدرس", max_length=255)
    working_hours_fa, working_hours_en, working_hours_ar = trio(
        "ساعات کاری", field=models.TextField, help_text="هر خط یک سطر")

    # Header
    topbar_enabled = models.BooleanField("نمایش نوار بالای هدر", default=True)
    topbar_help_text_fa, topbar_help_text_en, topbar_help_text_ar = trio("متن کنار تلفن (نوار بالا)", max_length=100)
    show_search = models.BooleanField("نمایش جست‌وجو در هدر", default=True)
    show_currency_switcher = models.BooleanField("نمایش انتخاب ارز", default=True)
    show_language_switcher = models.BooleanField("نمایش انتخاب زبان", default=True)

    # Footer
    footer_logo = models.ImageField(
        "لوگوی فوتر", upload_to="site/", null=True, blank=True,
        help_text="اختیاری. اگر آپلود شود در فوتر به‌جای لوگوی هدر نمایش داده می‌شود "
                  "(مثلاً نسخهٔ روشن لوگو برای پس‌زمینهٔ تیره). خالی = همان لوگوی هدر.")
    footer_logo_height = models.PositiveSmallIntegerField("ارتفاع لوگوی فوتر (پیکسل)", default=44)
    show_footer_logo_text = models.BooleanField(
        "نمایش نام سایت کنار لوگوی فوتر", default=True,
        help_text="فقط وقتی لوگوی فوتر آپلود شده باشد اثر دارد؛ در غیر این صورت تنظیم لوگوی هدر اعمال می‌شود.")
    footer_about_fa, footer_about_en, footer_about_ar = trio("متن درباره ما در فوتر", field=models.TextField)
    copyright_fa, copyright_en, copyright_ar = trio("متن کپی‌رایت", max_length=200)
    show_template_credit = models.BooleanField(
        "نمایش لینک سازندهٔ قالب", default=True,
        help_text="لایسنس BootstrapMade فقط با خرید نسخهٔ Pro اجازهٔ حذف این لینک را می‌دهد.")

    # Reviews
    reviews_login_required = models.BooleanField(
        "ثبت نظر و امتیاز فقط برای کاربران واردشده", default=True,
        help_text="روشن: فقط کاربرانی که وارد حساب خود شده‌اند می‌توانند نظر بدهند. "
                  "خاموش: کاربر مهمان هم می‌تواند با نوشتن نام خود نظر بدهد. "
                  "در هر دو حالت نظرها بعد از تایید شما نمایش داده می‌شوند.")

    # Maintenance
    maintenance_mode = models.BooleanField("حالت تعمیر و نگهداری", default=False,
                                           help_text="فقط کاربران staff سایت را می‌بینند.")
    maintenance_message_fa, maintenance_message_en, maintenance_message_ar = trio(
        "پیام صفحهٔ تعمیر", field=models.TextField)

    class Meta:
        verbose_name = "تنظیمات سایت"
        verbose_name_plural = "تنظیمات سایت"

    def __str__(self):
        return self.site_name or "تنظیمات سایت"

    site_name = i18n("site_name")
    tagline = i18n("tagline")
    home_seo_title = i18n("home_seo_title")
    default_meta_description = i18n("default_meta_description")
    address = i18n("address")
    working_hours = i18n("working_hours")
    topbar_help_text = i18n("topbar_help_text")
    footer_about = i18n("footer_about")
    copyright_text = i18n("copyright")
    maintenance_message = i18n("maintenance_message")

    @property
    def working_hours_lines(self):
        return [l for l in self.working_hours.splitlines() if l.strip()]

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1, defaults={
            "site_name_fa": "بابک راد", "site_name_en": "Babak Raad", "site_name_ar": "بابک راد"})
        return obj

    @classmethod
    def cached(cls):
        obj = cache.get("dash_settings")
        if obj is None:
            obj = cls.load()
            cache.set("dash_settings", obj, 300)
        return obj


class FooterColumn(models.Model):
    title_fa, title_en, title_ar = trio("عنوان ستون", max_length=100)
    order = models.PositiveSmallIntegerField("ترتیب", default=0)
    is_active = models.BooleanField("فعال", default=True)

    class Meta:
        ordering = ["order", "id"]
        verbose_name = "ستون فوتر"
        verbose_name_plural = "ستون‌های فوتر"

    title = i18n("title")

    def __str__(self):
        return self.title or f"ستون #{self.pk}"

    def clean(self):
        if not (self.title_fa or self.title_en or self.title_ar):
            from django.core.exceptions import ValidationError
            raise ValidationError({"title_fa": "حداقل یک عنوان لازم است."})


class MenuItem(models.Model):
    class Place(models.TextChoices):
        HEADER = "header", "منوی اصلی هدر"
        FOOTER = "footer", "لینک ستون فوتر"
        LEGAL = "legal", "لینک‌های پایین فوتر"

    place = models.CharField("جایگاه", max_length=10, choices=Place.choices, default=Place.HEADER)
    column = models.ForeignKey(FooterColumn, verbose_name="ستون فوتر", null=True, blank=True,
                               on_delete=models.CASCADE, related_name="items")
    parent = models.ForeignKey("self", verbose_name="زیرمنوی", null=True, blank=True,
                               on_delete=models.CASCADE, related_name="children")
    title_fa, title_en, title_ar = trio("عنوان", max_length=100)
    url = models.CharField("آدرس", max_length=300, blank=True,
                           help_text="آدرس کامل، مسیر مثل /fa/cart/، یا نام URL مثل cart:detail")
    new_tab = models.BooleanField("باز شدن در تب جدید", default=False)
    order = models.PositiveSmallIntegerField("ترتیب", default=0)
    is_active = models.BooleanField("فعال", default=True)

    class Meta:
        ordering = ["order", "id"]
        verbose_name = "آیتم منو"
        verbose_name_plural = "آیتم‌های منو"

    title = i18n("title")

    def __str__(self):
        return self.title or f"آیتم #{self.pk}"

    @property
    def resolved_url(self):
        return resolve_link(self.url) or "#"

    def clean(self):
        from django.core.exceptions import ValidationError
        errors = {}
        if not (self.title_fa or self.title_en or self.title_ar):
            errors["title_fa"] = "حداقل یک عنوان لازم است."
        if self.place == self.Place.FOOTER and not self.column_id:
            errors["column"] = "ستون فوتر را انتخاب کنید."
        if self.place != self.Place.FOOTER:
            self.column = None
        if self.parent_id:
            if self.place != self.Place.HEADER:
                errors["parent"] = "زیرمنو فقط برای هدر مجاز است."
            elif self.parent_id == self.pk or self.parent.parent_id:
                errors["parent"] = "فقط یک سطح زیرمنو مجاز است."
        if errors:
            raise ValidationError(errors)


class SocialLink(models.Model):
    PLATFORMS = [
        ("instagram", "اینستاگرام", "bi-instagram"), ("telegram", "تلگرام", "bi-telegram"),
        ("whatsapp", "واتساپ", "bi-whatsapp"), ("facebook", "فیسبوک", "bi-facebook"),
        ("x", "X (توییتر)", "bi-twitter-x"), ("youtube", "یوتیوب", "bi-youtube"),
        ("tiktok", "تیک‌تاک", "bi-tiktok"), ("pinterest", "پینترست", "bi-pinterest"),
        ("linkedin", "لینکدین", "bi-linkedin"), ("snapchat", "اسنپ‌چت", "bi-snapchat"),
        ("other", "سایر", "bi-link-45deg"),
    ]
    platform = models.CharField("پلتفرم", max_length=20, choices=[(k, n) for k, n, _ in PLATFORMS])
    url = models.URLField("آدرس")
    order = models.PositiveSmallIntegerField("ترتیب", default=0)
    is_active = models.BooleanField("فعال", default=True)

    class Meta:
        ordering = ["order", "id"]
        verbose_name = "شبکهٔ اجتماعی"
        verbose_name_plural = "شبکه‌های اجتماعی"

    def __str__(self):
        return self.get_platform_display()

    @property
    def icon(self):
        return {k: i for k, _, i in self.PLATFORMS}.get(self.platform, "bi-link-45deg")


class Announcement(models.Model):
    text_fa, text_en, text_ar = trio("متن اعلان", max_length=200)
    order = models.PositiveSmallIntegerField("ترتیب", default=0)
    is_active = models.BooleanField("فعال", default=True)

    class Meta:
        ordering = ["order", "id"]
        verbose_name = "اعلان نوار بالا"
        verbose_name_plural = "اعلان‌های نوار بالا"

    text = i18n("text")

    def __str__(self):
        return self.text or f"اعلان #{self.pk}"


# ---------------------------------------------------------------------------
# About page (templates/about.html): every text of the page is edited in the panel
# ---------------------------------------------------------------------------

ICON_VALIDATOR = RegexValidator(r"^bi-[a-z0-9-]+$", "آیکون باید با bi- شروع شود، مثل bi-star")

# "page:<slug>" and "product:<slug>" are what the panel's link picker stores (see dashboard/links.py)
LINK_TOKENS = {"page": "site_page", "product": "shop:product"}


def resolve_link(value):
    """A link typed or picked in the panel: full URL, path, #anchor, URL-pattern name, or a page:/product: token."""
    value = (value or "").strip()
    if not value:
        return ""
    if value.startswith(("http://", "https://", "/", "#", "tel:", "mailto:")):
        return value
    kind, _, arg = value.partition(":")
    if kind in LINK_TOKENS and arg:
        try:
            return reverse(LINK_TOKENS[kind], args=[arg])
        except NoReverseMatch:
            return value
    try:
        return reverse(value)
    except NoReverseMatch:
        return value


class AboutPage(models.Model):
    badge_fa, badge_en, badge_ar = trio('برچسب بالای عنوان', max_length=60)
    title_fa, title_en, title_ar = trio('عنوان اصلی', max_length=200)
    description_fa, description_en, description_ar = trio('توضیح کوتاه زیر عنوان', field=models.TextField)
    text_fa, text_en, text_ar = trio('متن اصلی', field=models.TextField, help_text='پاراگراف\u200cها را با یک خط خالی از هم جدا کنید.')
    show_features = models.BooleanField('نمایش بخش ویژگی\u200cها', default=True)
    video_image = models.ImageField('تصویر بخش ویدیو', upload_to='about/', null=True, blank=True)
    video_url = models.URLField('آدرس ویدیو', blank=True, help_text='اختیاری. لینک یوتیوب، ویمیو یا فایل ویدیو. خالی = دکمهٔ پخش نمایش داده نمی\u200cشود.')
    show_video = models.BooleanField('نمایش بخش ویدیو', default=True)
    show_stats = models.BooleanField('نمایش بخش آمار', default=True)
    show_testimonials = models.BooleanField('نمایش نظرات مشتریان', default=True)
    seo_title_fa, seo_title_en, seo_title_ar = trio('عنوان سئو', max_length=70)
    meta_description_fa, meta_description_en, meta_description_ar = trio('توضیح متا (سئو)', field=models.TextField)
    og_image = models.ImageField('تصویر اشتراک‌گذاری (OG)', upload_to='about/og/', null=True, blank=True,
                                 help_text='خالی = تصویر پیش‌فرض اشتراک‌گذاری سایت.')
    noindex = models.BooleanField('عدم نمایش در موتورهای جستجو (noindex)', default=False)
    updated_at = models.DateTimeField('آخرین ویرایش', auto_now=True)

    class Meta:
        verbose_name = 'صفحهٔ درباره ما'
        verbose_name_plural = 'صفحهٔ درباره ما'

    badge = i18n("badge")
    title = i18n("title")
    description = i18n("description")
    text = i18n("text")
    seo_title = i18n("seo_title")
    meta_description = i18n("meta_description")

    def __str__(self):
        return "صفحهٔ درباره ما"

    @property
    def paragraphs(self):
        """The main text as a list of paragraphs (separated by a blank line)."""
        return [p.strip() for p in self.text.replace("\r\n", "\n").split("\n\n") if p.strip()]

    @property
    def has_video(self):
        return bool(self.video_image)

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1, defaults={
            "badge_fa": "درباره ما", "badge_en": "About Us", "badge_ar": "من نحن",
            "title_fa": "بابک راد؛ فروشگاه آنلاین پوشاک", "title_en": "Babak Raad, an online clothing store",
            "title_ar": "بابک راد، متجر ملابس إلكتروني",
            "description_fa": "جنس، سایز و موجودی هر محصول را کامل ببینید و راحت سفارش دهید.",
            "description_en": "See the fabric, sizes and stock of every product and order with ease.",
            "description_ar": "اطّلع على القماش والمقاسات والمخزون لكل منتج واطلب بسهولة.",
        })
        return obj


class AboutFeature(models.Model):
    page = models.ForeignKey(AboutPage, verbose_name="صفحه", on_delete=models.CASCADE, related_name='features')
    icon = models.CharField('آیکون', max_length=40, default='bi-star', help_text='نام آیکون Bootstrap Icons، مثل bi-bullseye یا bi-truck (فهرست: icons.getbootstrap.com)', validators=[ICON_VALIDATOR])
    title_fa, title_en, title_ar = trio('عنوان', max_length=100)
    text_fa, text_en, text_ar = trio('توضیح', field=models.TextField)
    url = models.CharField('آدرس لینک', max_length=300, blank=True, help_text='اختیاری. آدرس کامل، مسیر مثل /fa/cart/ یا نام URL مثل cart:detail')
    order = models.PositiveSmallIntegerField('ترتیب', default=0)
    is_active = models.BooleanField('فعال', default=True)

    class Meta:
        ordering = ["order", "id"]
        verbose_name = 'ویژگی'
        verbose_name_plural = 'ویژگی\u200cها'

    title = i18n("title")
    text = i18n("text")

    def __str__(self):
        return self.title or f"ویژگی #{self.pk}"

    @property
    def resolved_url(self):
        return resolve_link(self.url)


class AboutStat(models.Model):
    page = models.ForeignKey(AboutPage, verbose_name="صفحه", on_delete=models.CASCADE, related_name='stats')
    icon = models.CharField('آیکون', max_length=40, default='bi-star', help_text='نام آیکون Bootstrap Icons، مثل bi-bullseye یا bi-truck (فهرست: icons.getbootstrap.com)', validators=[ICON_VALIDATOR])
    number = models.PositiveIntegerField('عدد', default=0)
    label_fa, label_en, label_ar = trio('عنوان آمار', max_length=80)
    note_fa, note_en, note_ar = trio('توضیح زیر عنوان', max_length=120)
    order = models.PositiveSmallIntegerField('ترتیب', default=0)
    is_active = models.BooleanField('فعال', default=True)

    class Meta:
        ordering = ["order", "id"]
        verbose_name = 'آمار'
        verbose_name_plural = 'آمارها'

    label = i18n("label")
    note = i18n("note")

    def __str__(self):
        return self.label or f"آمار #{self.pk}"


class AboutTestimonial(models.Model):
    page = models.ForeignKey(AboutPage, verbose_name="صفحه", on_delete=models.CASCADE, related_name='testimonials')
    name = models.CharField('نام', max_length=100)
    position_fa, position_en, position_ar = trio('سمت یا توضیح', max_length=100)
    text_fa, text_en, text_ar = trio('متن نظر', field=models.TextField)
    photo = models.ImageField('عکس', upload_to='about/people/', null=True, blank=True)
    highlight = models.BooleanField('برجسته', default=False)
    order = models.PositiveSmallIntegerField('ترتیب', default=0)
    is_active = models.BooleanField('فعال', default=True)

    class Meta:
        ordering = ["order", "id"]
        verbose_name = 'نظر مشتری'
        verbose_name_plural = 'نظرات مشتریان'

    position = i18n("position")
    text = i18n("text")

    def __str__(self):
        return self.name

    @property
    def initial(self):
        return self.name[:1]


# ---------------------------------------------------------------------------
# Site pages (templates/page.html): extra pages such as privacy policy or terms, created in the panel
# ---------------------------------------------------------------------------

class SitePage(models.Model):
    class Width(models.TextChoices):
        NARROW = "narrow", "باریک (مناسب متن‌های طولانی)"
        WIDE = "wide", "تمام عرض"

    slug = models.SlugField("نشانی صفحه (slug)", max_length=120, unique=True, allow_unicode=True,
                            help_text="بخش آخر آدرس صفحه؛ فقط حروف، عدد و خط تیره، مثلاً privacy. آدرس نهایی: /fa/p/privacy/")
    title_fa, title_en, title_ar = trio("عنوان برگه", max_length=200)
    content_fa, content_en, content_ar = trio("متن برگه", field=models.TextField)
    content_is_html = models.BooleanField(
        "متن با HTML نوشته شده است", default=False,
        help_text="روشن: متن به صورت HTML نمایش داده شود. خاموش: متن ساده؛ هر خط خالی یک پاراگراف تازه است.")
    hero_image = models.ImageField("تصویر بالای صفحه", upload_to="pages/", null=True, blank=True)
    width = models.CharField("عرض محتوا", max_length=10, choices=Width.choices, default=Width.NARROW)
    show_title_bar = models.BooleanField("نمایش نوار عنوان و مسیر صفحه", default=True)
    seo_title_fa, seo_title_en, seo_title_ar = trio("عنوان سئو", max_length=70)
    meta_description_fa, meta_description_en, meta_description_ar = trio("توضیح متا (سئو)", field=models.TextField)
    og_image = models.ImageField("تصویر اشتراک‌گذاری (OG)", upload_to="pages/og/", null=True, blank=True,
                                 help_text="خالی = تصویر بالای صفحه، و اگر آن هم نبود تصویر پیش‌فرض سایت.")
    canonical_url = models.URLField("آدرس کنونیکال", blank=True,
                                    help_text="فقط وقتی لازم است که محتوای این برگه در آدرس دیگری هم هست. خالی = آدرس خود برگه.")
    noindex = models.BooleanField(
        "عدم نمایش در موتورهای جستجو (noindex)", default=False,
        help_text="روشن: گوگل این برگه را ایندکس نکند و در نقشه سایت هم نیاید.")
    order = models.PositiveSmallIntegerField("ترتیب", default=0)
    is_active = models.BooleanField("منتشر شده", default=True)
    created_at = models.DateTimeField("تاریخ ایجاد", auto_now_add=True)
    updated_at = models.DateTimeField("آخرین ویرایش", auto_now=True)

    class Meta:
        ordering = ["order", "id"]
        verbose_name = "برگه"
        verbose_name_plural = "برگه\u200cهای سایت"

    title = i18n("title")
    content = i18n("content")
    seo_title = i18n("seo_title")
    meta_description = i18n("meta_description")

    def __str__(self):
        return self.title or self.slug

    def clean(self):
        from django.core.exceptions import ValidationError
        if not (self.title_fa or self.title_en or self.title_ar):
            raise ValidationError({"title_fa": "حداقل یک عنوان لازم است."})

    def get_absolute_url(self):
        return reverse("site_page", args=[self.slug])

    @property
    def seo_title_or_title(self):
        return self.seo_title or self.title

    @property
    def public_path(self):
        """Address of the Persian version (shown in the panel list)."""
        with override("fa"):
            return self.get_absolute_url()


@receiver([post_save, post_delete], sender=SiteSettings)
@receiver([post_save, post_delete], sender=FooterColumn)
@receiver([post_save, post_delete], sender=MenuItem)
@receiver([post_save, post_delete], sender=SocialLink)
@receiver([post_save, post_delete], sender=Announcement)
def _clear_site_cache(sender, **kwargs):
    cache.delete_many(["dash_settings"] + [f"dash_ctx:{c}" for c in LANGS])
