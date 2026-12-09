import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('shop', '0011_product_country_of_origin'),
    ]

    operations = [
        migrations.CreateModel(
            name='Garment',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=60, unique=True, verbose_name='نام تکه لباس')),
                ('order', models.PositiveSmallIntegerField(default=0, verbose_name='ترتیب نمایش')),
                ('name_en', models.CharField(blank=True, max_length=60, verbose_name='نام تکه لباس (English)')),
                ('name_ar', models.CharField(blank=True, max_length=60, verbose_name='نام تکه لباس (العربية)')),
            ],
            options={
                'verbose_name': 'تکه لباس',
                'verbose_name_plural': 'تکه‌های لباس (برای جدول سایز)',
                'ordering': ['order', 'name'],
            },
        ),
        migrations.AddField(
            model_name='sizechartrow',
            name='garment',
            field=models.ForeignKey(blank=True, help_text='جدول سایز این ردیف برای کدام تکه است؟ ردیف‌های هم‌تکه در یک جدول نمایش داده می‌شوند.', null=True, on_delete=django.db.models.deletion.PROTECT, related_name='size_chart_rows', to='shop.garment', verbose_name='مربوط به تکه'),
        ),
    ]
