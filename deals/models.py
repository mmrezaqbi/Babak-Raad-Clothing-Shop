"""
The deals page (/<lang>/deals/): its settings (one row, edited in the panel) and the single-size prices.

* ``DealsPageSettings``    – texts, which sections are shown, 3D effect, SEO.
* ``SingleSizeOffer``      – the price of one colour of a product that has only one or two sizes left. Entered on
                             the panel's "تک‌سایزها" screen; it applies in the cart and the order (deals/pricing.py).
* ``SingleSizeOfferPrice`` – the same price in the other currencies (prices are typed by hand per currency).
"""
from decimal import Decimal

from django.core.cache import cache
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from dashboard.models import i18n, trio
from shop.currency import BASE_CURRENCY, FOREIGN_CURRENCY_CHOICES
from shop.models import Color, Product

SORT_CHOICES = [
    ("discount", "بیشترین تخفیف"),
    ("newest", "جدیدترین"),
    ("price_asc", "ارزان‌ترین"),
    ("price_desc", "گران‌ترین"),
]
CHANGEFREQ_CHOICES = [
    ("always", "همیشه"),
    ("hourly", "ساعتی"),
    ("daily", "روزانه"),
    ("weekly", "هفتگی"),
    ("monthly", "ماهانه"),
]

CACHE_KEY = "deals_settings"


class DealsPageSettings(models.Model):
    """Single row (pk=1): everything about the deals page that is not a product."""

    # --- Publishing ------------------------------------------------------
    is_enabled = models.BooleanField(
        "صفحهٔ تخفیف‌ها منتشر شود", default=True,
        help_text="خاموش: صفحه برای بازدیدکنندگان ۴۰۴ می‌شود (کاربران staff همچنان پیش‌نمایش را می‌بینند) "
                  "و از نقشهٔ سایت خارج می‌شود.")

    # --- Top of the page -------------------------------------------------
    badge_fa, badge_en, badge_ar = trio("برچسب بالای عنوان", max_length=60)
    title_fa, title_en, title_ar = trio("عنوان صفحه (H1)", max_length=120,
                                        help_text="خالی = «تخفیف‌های ویژه».")
    subtitle_fa, subtitle_en, subtitle_ar = trio("توضیح کوتاه زیر عنوان", field=models.TextField)
    hero_image = models.ImageField(
        "تصویر پس‌زمینهٔ بالای صفحه", upload_to="deals/", null=True, blank=True,
        help_text="اختیاری. خالی = پس‌زمینهٔ گرادیان پیش‌فرض.")
    show_countdown = models.BooleanField(
        "نمایش شمارندهٔ معکوس", default=True,
        help_text="تا پایان نزدیک‌ترین تخفیفِ تاریخ‌دار. اگر هیچ تخفیفی تاریخ پایان نداشته باشد نمایش داده نمی‌شود.")
    enable_3d = models.BooleanField(
        "افکت سه‌بعدی و انیمیشن‌ها", default=True,
        help_text="کارت‌ها با حرکت ماوس کج می‌شوند و صحنهٔ بالای صفحه عمق دارد. "
                  "برای کاربرانی که انیمیشن را در سیستم خود خاموش کرده‌اند خودکار غیرفعال است.")

    # --- Discounted products ---------------------------------------------
    show_discounts = models.BooleanField("نمایش بخش محصولات تخفیف‌خورده", default=True)
    discounts_title_fa, discounts_title_en, discounts_title_ar = trio(
        "عنوان بخش محصولات تخفیف‌خورده", max_length=120, help_text="خالی = «محصولات تخفیف‌خورده».")
    discounts_subtitle_fa, discounts_subtitle_en, discounts_subtitle_ar = trio(
        "توضیح بخش محصولات تخفیف‌خورده", field=models.TextField)
    default_sort = models.CharField("مرتب‌سازی پیش‌فرض", max_length=12, choices=SORT_CHOICES, default="discount")
    per_page = models.PositiveSmallIntegerField(
        "تعداد محصول در هر صفحه", default=12, validators=[MinValueValidator(4), MaxValueValidator(48)])
    show_category_filter = models.BooleanField("نمایش فیلتر دسته‌بندی", default=True)
    low_stock_max_sizes = models.PositiveSmallIntegerField(
        "نمایش سایزهای باقی‌مانده هر رنگ (حداکثر تعداد سایز)", default=3, validators=[MaxValueValidator(10)],
        help_text="اگر از سایزهای یک رنگ فقط این تعداد (یا کمتر) موجود باشد، روی کارت‌ها و در صفحهٔ جزئیات محصول "
                  "نوشته می‌شود کدام سایزها موجودند تا مشتری الکی سایزها را امتحان نکند. ۰ = خاموش.")

    # --- SEO -------------------------------------------------------------
    seo_title_fa, seo_title_en, seo_title_ar = trio(
        "عنوان سئو (تگ title)", max_length=70,
        help_text="خالی = عنوان صفحه. بهتر است زیر ۶۰ نویسه باشد؛ نام سایت خودکار اضافه نمی‌شود.")
    meta_description_fa, meta_description_en, meta_description_ar = trio(
        "توضیح متا (meta description)", field=models.TextField,
        help_text="خالی = توضیح کوتاه زیر عنوان. حدود ۱۲۰ تا ۱۶۰ نویسه مناسب است.")
    meta_keywords_fa, meta_keywords_en, meta_keywords_ar = trio(
        "کلمات کلیدی (meta keywords)", max_length=300, help_text="با ویرگول جدا کنید.")
    focus_keyword = models.CharField(
        "کلیدواژهٔ کانونی", max_length=120, blank=True,
        help_text="عبارتی که می‌خواهید این صفحه برایش رتبه بگیرد؛ به کلمات کلیدی اضافه می‌شود.")
    og_image = models.ImageField(
        "تصویر اشتراک‌گذاری (OG)", upload_to="deals/og/", null=True, blank=True,
        help_text="خالی = تصویر پس‌زمینهٔ بالای صفحه، بعد تصویر پیش‌فرض سایت، بعد تصویر یکی از محصولات.")
    canonical_url = models.URLField(
        "آدرس کنونیکال", blank=True,
        help_text="فقط وقتی لازم است که همین محتوا در آدرس دیگری هم هست. خالی = آدرس خود صفحه (پیشنهادی).")
    noindex = models.BooleanField(
        "عدم نمایش در موتورهای جستجو (noindex)", default=False,
        help_text="روشن: گوگل این صفحه را ایندکس نکند و در نقشهٔ سایت هم نیاید.")
    structured_data = models.BooleanField(
        "داده‌های ساختاریافته (JSON-LD)", default=True,
        help_text="لیست محصولات و مسیر صفحه (breadcrumb) را برای گوگل در قالب schema.org می‌فرستد.")
    in_sitemap = models.BooleanField("نمایش در نقشهٔ سایت (sitemap.xml)", default=True)
    sitemap_priority = models.DecimalField(
        "اولویت در نقشهٔ سایت", max_digits=2, decimal_places=1, default=Decimal("0.8"),
        validators=[MinValueValidator(Decimal("0.0")), MaxValueValidator(Decimal("1.0"))],
        help_text="عددی بین ۰ تا ۱.")
    sitemap_changefreq = models.CharField(
        "دفعات تغییر در نقشهٔ سایت", max_length=10, choices=CHANGEFREQ_CHOICES, default="daily")

    updated_at = models.DateTimeField("آخرین ویرایش", auto_now=True)

    class Meta:
        verbose_name = "تنظیمات صفحهٔ تخفیف‌ها"
        verbose_name_plural = "تنظیمات صفحهٔ تخفیف‌ها"

    def __str__(self):
        return "صفحهٔ تخفیف‌ها"

    badge = i18n("badge")
    title = i18n("title")
    subtitle = i18n("subtitle")
    discounts_title = i18n("discounts_title")
    discounts_subtitle = i18n("discounts_subtitle")
    seo_title = i18n("seo_title")
    meta_description = i18n("meta_description")
    meta_keywords = i18n("meta_keywords")

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1, defaults={
            "badge_fa": "فروش ویژه", "badge_en": "Special sale", "badge_ar": "تخفیضات خاصة",
            "title_fa": "تخفیف‌های ویژه", "title_en": "Hot Deals", "title_ar": "عروض مميزة",
            "subtitle_fa": "محصولات تخفیف‌خورده و آخرین سایزهای باقی‌مانده را با قیمت ویژه ببینید.",
            "subtitle_en": "Discounted products and the last remaining sizes, at special prices.",
            "subtitle_ar": "منتجات مخفّضة وآخر المقاسات المتبقية بأسعار خاصة.",
            "discounts_title_fa": "محصولات تخفیف‌خورده", "discounts_title_en": "Discounted products",
            "discounts_title_ar": "منتجات مخفّضة",
        })
        return obj

    @classmethod
    def cached(cls):
        obj = cache.get(CACHE_KEY)
        if obj is None:
            obj = cls.load()
            cache.set(CACHE_KEY, obj, 300)
        return obj

    @property
    def keyword_list(self):
        """Focus keyword + the typed keywords of the active language, without duplicates."""
        terms = ([self.focus_keyword] if self.focus_keyword else []) + [
            t.strip() for t in self.meta_keywords.replace("،", ",").split(",") if t.strip()]
        seen, out = set(), []
        for term in terms:
            if term.casefold() not in seen:
                seen.add(term.casefold())
                out.append(term)
        return out


@receiver([post_save, post_delete], sender=DealsPageSettings)
def _clear_settings_cache(sender, **kwargs):
    cache.delete(CACHE_KEY)


# ---------------------------------------------------------------------------
# Single-size prices
# ---------------------------------------------------------------------------

class SingleSizeOffer(models.Model):
    """
    The price of one colour of a product while only one or two of its sizes are left.

    ``max_sizes`` is how many sizes were left when the price was saved. The price stops applying as soon as the
    colour has more sizes in stock than that. It counts sizes, not units, so it applies again if the colour later
    drops back to that many sizes.
    """
    product = models.ForeignKey(
        Product, verbose_name="محصول", on_delete=models.CASCADE, related_name="single_size_offers")
    color = models.ForeignKey(
        Color, verbose_name="رنگ", null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    price = models.DecimalField(
        "قیمت تک‌سایز (تومان)", max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0"))])
    max_sizes = models.PositiveSmallIntegerField("تعداد سایز هنگام ثبت", default=1)
    updated_at = models.DateTimeField("آخرین ویرایش", auto_now=True)

    class Meta:
        ordering = ["-updated_at", "-id"]
        verbose_name = "قیمت تک‌سایز"
        verbose_name_plural = "قیمت‌های تک‌سایز"
        constraints = [
            models.UniqueConstraint(fields=["product", "color"], name="uniq_singlesize_color",
                                    condition=Q(color__isnull=False)),
            models.UniqueConstraint(fields=["product"], name="uniq_singlesize_no_color",
                                    condition=Q(color__isnull=True)),
        ]

    def __str__(self):
        return f"{self.product_id} / {self.color_id or '-'}"

    def price_in(self, currency):
        """The price in `currency`, or None when none was entered for it."""
        if currency == BASE_CURRENCY:
            return self.price
        row = next((r for r in self.prices.all() if r.currency == currency), None)
        return row.price if row is not None else None


class SingleSizeOfferPrice(models.Model):
    """Hand-entered single-size price in a currency other than Toman."""
    offer = models.ForeignKey(SingleSizeOffer, on_delete=models.CASCADE, related_name="prices")
    currency = models.CharField("ارز", max_length=3, choices=FOREIGN_CURRENCY_CHOICES)
    price = models.DecimalField(
        "قیمت", max_digits=12, decimal_places=3, validators=[MinValueValidator(Decimal("0"))])

    class Meta:
        ordering = ["currency"]
        verbose_name = "قیمت تک‌سایز به ارز دیگر"
        verbose_name_plural = "قیمت‌های تک‌سایز به ارزهای دیگر"
        constraints = [
            models.UniqueConstraint(fields=["offer", "currency"], name="uniq_singlesize_price_per_currency"),
        ]

    def __str__(self):
        return f"{self.offer_id} - {self.currency}"
