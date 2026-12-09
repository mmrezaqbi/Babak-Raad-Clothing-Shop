import django.core.validators
import django.db.models.deletion
from decimal import Decimal
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("shop", "0004_product_variants"),
    ]

    operations = [
        migrations.CreateModel(
            name="ProductPrice",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("currency", models.CharField(choices=[("USD", "دلار آمریکا"), ("OMR", "ریال عمان"), ("IQD", "دینار عراق"), ("KWD", "دینار کویت"), ("BHD", "دینار بحرین"), ("JOD", "دینار اردن")], max_length=3, verbose_name="ارز")),
                ("price", models.DecimalField(decimal_places=3, max_digits=12, validators=[django.core.validators.MinValueValidator(Decimal("0"))], verbose_name="قیمت")),
                ("special_price", models.DecimalField(blank=True, decimal_places=3, max_digits=12, null=True, validators=[django.core.validators.MinValueValidator(Decimal("0"))], verbose_name="قیمت ویژه")),
                ("product", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="currency_prices", to="shop.product")),
            ],
            options={
                "verbose_name": "قیمت ارزی",
                "verbose_name_plural": "قیمت‌های ارزی",
                "ordering": ["currency"],
                "constraints": [models.UniqueConstraint(fields=("product", "currency"), name="uniq_price_per_currency")],
            },
        ),
    ]
