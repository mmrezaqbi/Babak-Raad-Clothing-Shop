from django.db import migrations, models


class Migration(migrations.Migration):
    """English / Arabic translations of products and categories (empty = Persian text is shown)."""

    dependencies = [
        ("shop", "0005_productprice"),
    ]

    operations = [
        migrations.AddField(
            model_name="category",
            name="name_en",
            field=models.CharField(blank=True, max_length=120, verbose_name="نام دسته‌بندی (English)"),
        ),
        migrations.AddField(
            model_name="category",
            name="name_ar",
            field=models.CharField(blank=True, max_length=120, verbose_name="نام دسته‌بندی (العربية)"),
        ),
        migrations.AddField(
            model_name="category",
            name="description_en",
            field=models.TextField(blank=True, verbose_name="توضیحات (English)"),
        ),
        migrations.AddField(
            model_name="category",
            name="description_ar",
            field=models.TextField(blank=True, verbose_name="توضیحات (العربية)"),
        ),
        migrations.AddField(
            model_name="category",
            name="seo_title_en",
            field=models.CharField(blank=True, max_length=70, verbose_name="عنوان سئو (English)"),
        ),
        migrations.AddField(
            model_name="category",
            name="seo_title_ar",
            field=models.CharField(blank=True, max_length=70, verbose_name="عنوان سئو (العربية)"),
        ),
        migrations.AddField(
            model_name="category",
            name="meta_description_en",
            field=models.CharField(blank=True, max_length=320, verbose_name="متا دسکریپشن (English)"),
        ),
        migrations.AddField(
            model_name="category",
            name="meta_description_ar",
            field=models.CharField(blank=True, max_length=320, verbose_name="متا دسکریپشن (العربية)"),
        ),
        migrations.AddField(
            model_name="product",
            name="name_en",
            field=models.CharField(blank=True, max_length=255, verbose_name="نام محصول (English)"),
        ),
        migrations.AddField(
            model_name="product",
            name="name_ar",
            field=models.CharField(blank=True, max_length=255, verbose_name="نام محصول (العربية)"),
        ),
        migrations.AddField(
            model_name="product",
            name="description_en",
            field=models.TextField(blank=True, verbose_name="توضیحات HTML (English)"),
        ),
        migrations.AddField(
            model_name="product",
            name="description_ar",
            field=models.TextField(blank=True, verbose_name="توضیحات HTML (العربية)"),
        ),
        migrations.AddField(
            model_name="product",
            name="fabric_en",
            field=models.CharField(blank=True, max_length=150, verbose_name="جنس پارچه (English)"),
        ),
        migrations.AddField(
            model_name="product",
            name="fabric_ar",
            field=models.CharField(blank=True, max_length=150, verbose_name="جنس پارچه (العربية)"),
        ),
        migrations.AddField(
            model_name="product",
            name="seo_title_en",
            field=models.CharField(blank=True, max_length=70, verbose_name="عنوان سئو (English)"),
        ),
        migrations.AddField(
            model_name="product",
            name="seo_title_ar",
            field=models.CharField(blank=True, max_length=70, verbose_name="عنوان سئو (العربية)"),
        ),
        migrations.AddField(
            model_name="product",
            name="meta_description_en",
            field=models.CharField(blank=True, max_length=320, verbose_name="متا دسکریپشن (English)"),
        ),
        migrations.AddField(
            model_name="product",
            name="meta_description_ar",
            field=models.CharField(blank=True, max_length=320, verbose_name="متا دسکریپشن (العربية)"),
        ),
    ]
