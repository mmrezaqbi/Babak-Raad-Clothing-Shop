import django.db.models.deletion
from django.db import migrations, models
from django.db.models import Q

import payments.models

PROVIDERS = [
    ("zarinpal", "زرین‌پال"), ("zibal", "زیبال"), ("sep", "سامان کیش (SEP)"), ("mellat", "به‌پرداخت ملت"),
    ("vandar", "وندار"), ("payping", "پی‌پینگ"), ("nextpay", "نکست‌پی"), ("aqayepardakht", "آقای پرداخت"),
]


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ("orders", "0004_order_currency"),
    ]

    operations = [
        migrations.CreateModel(
            name="PaymentSettings",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("mode", models.CharField(choices=[("online", "اتصال مستقیم به درگاه پرداخت (فقط آنلاین)"), ("cod", "پرداخت پس از تحویل (در محل)"), ("both", "هر دو؛ انتخاب با مشتری")], default="both", max_length=10, verbose_name="نوع تسویه")),
                ("card_to_card_enabled", models.BooleanField(default=True, help_text="فقط در حالت «هر دو» اثر دارد.", verbose_name="کارت به کارت هم فعال باشد")),
                ("cod_for_foreign_currency", models.BooleanField(default=True, help_text="درگاه‌های ایرانی فقط تومان/ریال می‌گیرند. این گزینه در حالت «فقط آنلاین» اثر دارد؛ اگر خاموش باشد مشتریان با ارز دیگر نمی‌توانند سفارش دهند.", verbose_name="برای ارزهای غیر تومان، پرداخت در محل مجاز باشد")),
                ("callback_base_url", models.URLField(blank=True, help_text="مثل https://example.com (دامنه‌ای که در درگاه ثبت کرده‌اید). خالی = دامنهٔ همان درخواست.", verbose_name="آدرس سایت برای بازگشت از بانک")),
            ],
            options={"verbose_name": "تنظیمات تسویه", "verbose_name_plural": "تنظیمات تسویه"},
        ),
        migrations.CreateModel(
            name="PaymentGateway",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("provider", models.CharField(choices=PROVIDERS, help_text="فیلدهای لازم: زرین‌پال و زیبال: مرچنت کد. آقای پرداخت: پین (در مرچنت کد). وندار، پی‌پینگ و نکست‌پی: کلید API. سامان: شماره ترمینال. ملت: ترمینال، نام کاربری و رمز.", max_length=20, verbose_name="درگاه")),
                ("title", models.CharField(blank=True, help_text="خالی = نام درگاه", max_length=80, verbose_name="عنوان نمایشی (فارسی)")),
                ("title_en", models.CharField(blank=True, max_length=80, verbose_name="عنوان نمایشی (English)")),
                ("title_ar", models.CharField(blank=True, max_length=80, verbose_name="عنوان نمایشی (العربية)")),
                ("is_active", models.BooleanField(default=False, verbose_name="فعال")),
                ("sandbox", models.BooleanField(default=False, help_text="فقط زرین‌پال، زیبال و آقای پرداخت. پول واقعی جابه‌جا نمی‌شود ولی سفارش «پرداخت شده» ثبت می‌شود؛ روی سایت واقعی خاموش باشد.", verbose_name="حالت آزمایشی (Sandbox)")),
                ("order", models.PositiveSmallIntegerField(default=0, help_text="اولین درگاه فعال پیش‌فرض است.", verbose_name="ترتیب")),
                ("merchant_id", models.CharField(blank=True, max_length=200, verbose_name="مرچنت کد / کد پذیرنده / پین")),
                ("api_key", models.CharField(blank=True, max_length=1000, verbose_name="کلید API / توکن")),
                ("terminal_id", models.CharField(blank=True, max_length=50, verbose_name="شماره ترمینال")),
                ("username", models.CharField(blank=True, max_length=100, verbose_name="نام کاربری")),
                ("password", models.CharField(blank=True, max_length=200, verbose_name="رمز عبور")),
            ],
            options={"verbose_name": "درگاه پرداخت", "verbose_name_plural": "درگاه‌های پرداخت", "ordering": ["order", "id"]},
        ),
        migrations.CreateModel(
            name="PaymentTransaction",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("provider", models.CharField(choices=PROVIDERS, max_length=20, verbose_name="نوع درگاه")),
                ("sandbox", models.BooleanField(default=False, verbose_name="آزمایشی")),
                ("key", models.CharField(default=payments.models.make_key, editable=False, max_length=40, unique=True, verbose_name="شناسه بازگشت")),
                ("numeric_id", models.BigIntegerField(editable=False, unique=True, verbose_name="شماره درخواست")),
                ("amount", models.PositiveBigIntegerField(verbose_name="مبلغ (تومان)")),
                ("language", models.CharField(default="fa", max_length=5, verbose_name="زبان")),
                ("status", models.CharField(choices=[("pending", "در حال ایجاد"), ("processing", "ارسال به بانک"), ("verifying", "در حال بررسی"), ("unknown", "نامشخص (نیاز به بررسی)"), ("paid", "موفق"), ("failed", "ناموفق")], db_index=True, default="pending", max_length=12, verbose_name="وضعیت")),
                ("authority", models.CharField(blank=True, max_length=1000, verbose_name="کد ارجاع درگاه")),
                ("ref_id", models.CharField(blank=True, max_length=200, verbose_name="شماره پیگیری")),
                ("card_pan", models.CharField(blank=True, max_length=40, verbose_name="شماره کارت")),
                ("message", models.TextField(blank=True, verbose_name="پیام / خطا")),
                ("admin_note", models.TextField(blank=True, verbose_name="یادداشت مدیر")),
                ("callback_data", models.JSONField(blank=True, default=dict, verbose_name="داده‌های بازگشتی")),
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="ایجاد")),
                ("updated_at", models.DateTimeField(auto_now=True, verbose_name="آخرین تغییر")),
                ("gateway", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="transactions", to="payments.paymentgateway", verbose_name="درگاه")),
                ("order", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="transactions", to="orders.order", verbose_name="سفارش")),
            ],
            options={"verbose_name": "تراکنش", "verbose_name_plural": "تراکنش‌ها", "ordering": ["-created_at", "-pk"]},
        ),
        migrations.AddConstraint(
            model_name="paymenttransaction",
            constraint=models.UniqueConstraint(
                condition=Q(("sandbox", False), ("status", "paid")) & ~Q(("ref_id", "")),
                fields=("provider", "ref_id"), name="uniq_paid_reference"),
        ),
    ]
