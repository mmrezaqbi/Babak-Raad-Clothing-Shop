import django.core.validators
from decimal import Decimal
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("orders", "0003_order_stock_restored_orderitem_variant"),
    ]

    operations = [
        migrations.AddField(
            model_name="order",
            name="currency",
            field=models.CharField(choices=[("IRT", "تومان"), ("USD", "دلار آمریکا"), ("OMR", "ریال عمان"), ("IQD", "دینار عراق"), ("KWD", "دینار کویت"), ("BHD", "دینار بحرین"), ("JOD", "دینار اردن")], db_index=True, default="IRT", max_length=3, verbose_name="ارز"),
        ),
        migrations.AlterField(
            model_name="order",
            name="subtotal",
            field=models.DecimalField(default=0, decimal_places=3, max_digits=17, verbose_name="جمع قیمت اصلی"),
        ),
        migrations.AlterField(
            model_name="order",
            name="discount_total",
            field=models.DecimalField(default=0, decimal_places=3, max_digits=17, verbose_name="مجموع تخفیف"),
        ),
        migrations.AlterField(
            model_name="order",
            name="shipping_cost",
            field=models.DecimalField(default=0, validators=[django.core.validators.MinValueValidator(Decimal("0"))], decimal_places=3, max_digits=15, verbose_name="هزینه ارسال"),
        ),
        migrations.AlterField(
            model_name="order",
            name="total",
            field=models.DecimalField(default=0, decimal_places=3, max_digits=17, verbose_name="مبلغ نهایی"),
        ),
        migrations.AlterField(
            model_name="orderitem",
            name="unit_price",
            field=models.DecimalField(blank=True, null=True, decimal_places=3, max_digits=15, verbose_name="قیمت واحد پرداختی"),
        ),
        migrations.AlterField(
            model_name="orderitem",
            name="original_unit_price",
            field=models.DecimalField(blank=True, null=True, decimal_places=3, max_digits=15, verbose_name="قیمت واحد اصلی"),
        ),
    ]
