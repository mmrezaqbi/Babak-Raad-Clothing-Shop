from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('shop', '0010_reviews'),
    ]

    operations = [
        migrations.AddField(
            model_name='product',
            name='country_of_origin',
            field=models.CharField(blank=True, help_text='مثلاً ایران، ترکیه، چین', max_length=100, verbose_name='کشور تولید کننده'),
        ),
        migrations.AddField(
            model_name='product',
            name='country_of_origin_en',
            field=models.CharField(blank=True, max_length=100, verbose_name='کشور تولید کننده (English)'),
        ),
        migrations.AddField(
            model_name='product',
            name='country_of_origin_ar',
            field=models.CharField(blank=True, max_length=100, verbose_name='کشور تولید کننده (العربية)'),
        ),
    ]
