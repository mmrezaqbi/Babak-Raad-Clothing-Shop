from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('shop', '0012_garment_size_chart'),
    ]

    operations = [
        migrations.AddField(
            model_name='product',
            name='season',
            field=models.CharField(blank=True, choices=[('spring', 'بهار'), ('summer', 'تابستان'), ('autumn', 'پاییز'), ('winter', 'زمستان'), ('all', 'چهارفصل')], db_index=True, help_text='برای فیلتر فروشگاه. «چهارفصل» در فیلتر هر فصل نمایش داده می‌شود.', max_length=10, verbose_name='فصل'),
        ),
    ]
