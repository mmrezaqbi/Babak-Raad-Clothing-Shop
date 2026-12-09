from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('dashboard', '0004_sitepage'),
    ]

    operations = [
        migrations.AddField(
            model_name='sitesettings',
            name='footer_logo',
            field=models.ImageField(blank=True, help_text='اختیاری. اگر آپلود شود در فوتر به‌جای لوگوی هدر نمایش داده می‌شود (مثلاً نسخهٔ روشن لوگو برای پس‌زمینهٔ تیره). خالی = همان لوگوی هدر.', null=True, upload_to='site/', verbose_name='لوگوی فوتر'),
        ),
        migrations.AddField(
            model_name='sitesettings',
            name='footer_logo_height',
            field=models.PositiveSmallIntegerField(default=44, verbose_name='ارتفاع لوگوی فوتر (پیکسل)'),
        ),
        migrations.AddField(
            model_name='sitesettings',
            name='show_footer_logo_text',
            field=models.BooleanField(default=True, help_text='فقط وقتی لوگوی فوتر آپلود شده باشد اثر دارد؛ در غیر این صورت تنظیم لوگوی هدر اعمال می‌شود.', verbose_name='نمایش نام سایت کنار لوگوی فوتر'),
        ),
    ]
