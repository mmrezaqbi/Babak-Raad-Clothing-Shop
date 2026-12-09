from django.db import migrations, models


def trio(model_name, base, label, max_length=None, help_text=""):
    """AddField operations for <base>_fa / _en / _ar (blank CharFields)."""
    names = {"fa": "فارسی", "en": "English", "ar": "العربية"}
    kw = {"blank": True, "max_length": max_length}
    if help_text:
        kw["help_text"] = help_text
    return [
        migrations.AddField(
            model_name=model_name,
            name=f"{base}_{code}",
            field=models.CharField(verbose_name=f"{label} ({names[code]})", **kw),
        )
        for code in ("fa", "en", "ar")
    ]


class Migration(migrations.Migration):

    dependencies = [
        ("dashboard", "0005_footer_logo"),
    ]

    operations = [
        # ---- SiteSettings ------------------------------------------------------------------------------
        *trio("sitesettings", "home_seo_title", "عنوان سئوی صفحهٔ اصلی", 70,
              "عنوانی که در تب مرورگر و نتایج گوگل برای صفحهٔ اصلی نمایش داده می‌شود. خالی = نام سایت."),
        migrations.AddField(
            model_name="sitesettings",
            name="google_site_verification",
            field=models.CharField(blank=True, max_length=120, verbose_name="کد تأیید مالکیت گوگل (Search Console)",
                                   help_text="فقط مقدار content از تگ google-site-verification؛ نه کل تگ."),
        ),
        migrations.AddField(
            model_name="sitesettings",
            name="bing_site_verification",
            field=models.CharField(blank=True, max_length=120, verbose_name="کد تأیید مالکیت بینگ",
                                   help_text="فقط مقدار content از تگ msvalidate.01؛ نه کل تگ."),
        ),

        # ---- AboutPage ---------------------------------------------------------------------------------
        *trio("aboutpage", "seo_title", "عنوان سئو", 70),
        migrations.AddField(
            model_name="aboutpage",
            name="og_image",
            field=models.ImageField(blank=True, null=True, upload_to="about/og/", verbose_name="تصویر اشتراک‌گذاری (OG)",
                                    help_text="خالی = تصویر پیش‌فرض اشتراک‌گذاری سایت."),
        ),
        migrations.AddField(
            model_name="aboutpage",
            name="noindex",
            field=models.BooleanField(default=False, verbose_name="عدم نمایش در موتورهای جستجو (noindex)"),
        ),

        # ---- SitePage ----------------------------------------------------------------------------------
        *trio("sitepage", "seo_title", "عنوان سئو", 70),
        migrations.AddField(
            model_name="sitepage",
            name="og_image",
            field=models.ImageField(blank=True, null=True, upload_to="pages/og/", verbose_name="تصویر اشتراک‌گذاری (OG)",
                                    help_text="خالی = تصویر بالای صفحه، و اگر آن هم نبود تصویر پیش‌فرض سایت."),
        ),
        migrations.AddField(
            model_name="sitepage",
            name="canonical_url",
            field=models.URLField(blank=True, verbose_name="آدرس کنونیکال",
                                  help_text="فقط وقتی لازم است که محتوای این برگه در آدرس دیگری هم هست. خالی = آدرس خود برگه."),
        ),
    ]
