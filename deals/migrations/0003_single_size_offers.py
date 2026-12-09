"""
Removes the old single-size special prices (and their page settings) and adds the per-colour single-size price.
The old tables are dropped: prices stored in them are not carried over.
"""
from decimal import Decimal

import django.core.validators
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('shop', '0013_product_season'),
        ('deals', '0002_low_stock_max_sizes'),
    ]

    operations = [
        migrations.DeleteModel(name='OneSizeOfferPrice'),
        migrations.DeleteModel(name='OneSizeOffer'),
        migrations.RemoveField(model_name='dealspagesettings', name='show_onesize'),
        migrations.RemoveField(model_name='dealspagesettings', name='onesize_first'),
        migrations.RemoveField(model_name='dealspagesettings', name='onesize_title_fa'),
        migrations.RemoveField(model_name='dealspagesettings', name='onesize_title_en'),
        migrations.RemoveField(model_name='dealspagesettings', name='onesize_title_ar'),
        migrations.RemoveField(model_name='dealspagesettings', name='onesize_subtitle_fa'),
        migrations.RemoveField(model_name='dealspagesettings', name='onesize_subtitle_en'),
        migrations.RemoveField(model_name='dealspagesettings', name='onesize_subtitle_ar'),
        migrations.RemoveField(model_name='dealspagesettings', name='onesize_limit'),
        migrations.CreateModel(
            name='SingleSizeOffer',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('price', models.DecimalField(decimal_places=2, max_digits=12, validators=[django.core.validators.MinValueValidator(Decimal('0'))], verbose_name='قیمت تک‌سایز (تومان)')),
                ('max_sizes', models.PositiveSmallIntegerField(default=1, verbose_name='تعداد سایز هنگام ثبت')),
                ('updated_at', models.DateTimeField(auto_now=True, verbose_name='آخرین ویرایش')),
                ('color', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='+', to='shop.color', verbose_name='رنگ')),
                ('product', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='single_size_offers', to='shop.product', verbose_name='محصول')),
            ],
            options={
                'verbose_name': 'قیمت تک‌سایز',
                'verbose_name_plural': 'قیمت‌های تک‌سایز',
                'ordering': ['-updated_at', '-id'],
                'constraints': [
                    models.UniqueConstraint(condition=models.Q(('color__isnull', False)), fields=('product', 'color'), name='uniq_singlesize_color'),
                    models.UniqueConstraint(condition=models.Q(('color__isnull', True)), fields=('product',), name='uniq_singlesize_no_color'),
                ],
            },
        ),
        migrations.CreateModel(
            name='SingleSizeOfferPrice',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('currency', models.CharField(choices=[('USD', 'دلار آمریکا'), ('OMR', 'ریال عمان'), ('IQD', 'دینار عراق'), ('KWD', 'دینار کویت'), ('BHD', 'دینار بحرین'), ('JOD', 'دینار اردن')], max_length=3, verbose_name='ارز')),
                ('price', models.DecimalField(decimal_places=3, max_digits=12, validators=[django.core.validators.MinValueValidator(Decimal('0'))], verbose_name='قیمت')),
                ('offer', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='prices', to='deals.singlesizeoffer')),
            ],
            options={
                'verbose_name': 'قیمت تک‌سایز به ارز دیگر',
                'verbose_name_plural': 'قیمت‌های تک‌سایز به ارزهای دیگر',
                'ordering': ['currency'],
                'constraints': [
                    models.UniqueConstraint(fields=('offer', 'currency'), name='uniq_singlesize_price_per_currency'),
                ],
            },
        ),
    ]
