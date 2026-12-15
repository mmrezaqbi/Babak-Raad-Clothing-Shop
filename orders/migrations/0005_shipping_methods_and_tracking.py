import decimal

import django.core.validators
import django.db.models.deletion
from django.db import migrations, models


CURRENCIES = [("IRT", "تومان"), ("USD", "دلار آمریکا"), ("OMR", "ریال عمان"),
              ("IQD", "دینار عراق"), ("KWD", "دینار کویت"), ("BHD", "دینار بحرین"), ("JOD", "دینار اردن")]


def create_default_shipping(apps, schema_editor):
    Method = apps.get_model("orders", "ShippingMethod")
    Rate = apps.get_model("orders", "ShippingRate")
    method = Method.objects.create(
        name="ارسال معمولی", name_en="Standard delivery", name_ar="التوصيل القياسي",
        description="ارسال سفارش به نشانی ثبت‌شده", description_en="Delivery to your address",
        description_ar="التوصيل إلى عنوانك", delivery_time="زمان تحویل با توجه به مقصد متفاوت است",
        delivery_time_en="Delivery time depends on destination", delivery_time_ar="تختلف مدة التوصيل حسب الوجهة",
        enabled_languages=["fa", "en", "ar"], countries="", is_active=True, order=0,
    )
    Rate.objects.bulk_create([Rate(method=method, currency=code, price=decimal.Decimal("0"), is_active=True)
                              for code, _ in CURRENCIES])


class Migration(migrations.Migration):
    dependencies = [("orders", "0004_order_currency")]

    operations = [
        migrations.CreateModel(
            name="ShippingMethod",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=100, verbose_name="نام روش ارسال")),
                ("name_en", models.CharField(blank=True, max_length=100, verbose_name="نام روش ارسال (انگلیسی)")),
                ("name_ar", models.CharField(blank=True, max_length=100, verbose_name="نام روش ارسال (عربی)")),
                ("description", models.CharField(blank=True, max_length=240, verbose_name="توضیحات")),
                ("description_en", models.CharField(blank=True, max_length=240, verbose_name="توضیحات (انگلیسی)")),
                ("description_ar", models.CharField(blank=True, max_length=240, verbose_name="توضیحات (عربی)")),
                ("delivery_time", models.CharField(blank=True, max_length=100, verbose_name="زمان تقریبی تحویل")),
                ("delivery_time_en", models.CharField(blank=True, max_length=100, verbose_name="زمان تحویل (انگلیسی)")),
                ("delivery_time_ar", models.CharField(blank=True, max_length=100, verbose_name="زمان تحویل (عربی)")),
                ("enabled_languages", models.JSONField(default=list, help_text="روش ارسال فقط در زبان‌های انتخاب‌شده نمایش داده می‌شود.", verbose_name="زبان‌های فعال")),
                ("countries", models.CharField(blank=True, help_text="کدهای ISO دوحرفی جداشده با ویرگول، مانند IR,OM,AE؛ خالی یعنی همهٔ کشورها.", max_length=500, verbose_name="کشورهای مجاز")),
                ("is_active", models.BooleanField(default=True, verbose_name="فعال")),
                ("order", models.PositiveSmallIntegerField(default=0, verbose_name="ترتیب نمایش")),
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="ایجاد")),
                ("updated_at", models.DateTimeField(auto_now=True, verbose_name="ویرایش")),
            ],
            options={"verbose_name": "روش ارسال", "verbose_name_plural": "روش‌های ارسال", "ordering": ("order", "id")},
        ),
        migrations.CreateModel(
            name="ShippingRate",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("currency", models.CharField(choices=CURRENCIES, max_length=3, verbose_name="ارز")),
                ("price", models.DecimalField(decimal_places=3, default=0, max_digits=15, validators=[django.core.validators.MinValueValidator(decimal.Decimal("0"))], verbose_name="هزینه ارسال")),
                ("free_shipping_over", models.DecimalField(blank=True, decimal_places=3, help_text="اختیاری؛ خالی یعنی ارسال رایگان نداریم.", max_digits=15, null=True, validators=[django.core.validators.MinValueValidator(decimal.Decimal("0"))], verbose_name="ارسال رایگان از مبلغ سبد")),
                ("is_active", models.BooleanField(default=True, verbose_name="فعال")),
                ("method", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="rates", to="orders.shippingmethod", verbose_name="روش ارسال")),
            ],
            options={"verbose_name": "نرخ ارسال", "verbose_name_plural": "نرخ‌های ارسال", "ordering": ("currency",)},
        ),
        migrations.AddConstraint(model_name="shippingrate", constraint=models.UniqueConstraint(fields=("method", "currency"), name="orders_shiprate_method_currency_uniq")),
        migrations.AddField(model_name="order", name="shipping_method", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="orders", to="orders.shippingmethod", verbose_name="روش ارسال")),
        migrations.AddField(model_name="order", name="shipping_method_name", field=models.CharField(blank=True, max_length=100, verbose_name="نام روش ارسال (ثبت زمان سفارش)")),
        migrations.AddField(model_name="order", name="shipping_delivery_time", field=models.CharField(blank=True, max_length=100, verbose_name="زمان تقریبی تحویل (ثبت زمان سفارش)")),
        migrations.AddField(model_name="order", name="tracking_number", field=models.CharField(blank=True, max_length=100, verbose_name="کد رهگیری مرسوله")),
        migrations.AddField(model_name="order", name="tracking_url", field=models.URLField(blank=True, max_length=500, verbose_name="لینک رهگیری مرسوله")),
        migrations.AddField(model_name="order", name="shipped_at", field=models.DateTimeField(blank=True, null=True, verbose_name="زمان تحویل به شرکت حمل")),
        migrations.RunPython(create_default_shipping, migrations.RunPython.noop),
    ]
