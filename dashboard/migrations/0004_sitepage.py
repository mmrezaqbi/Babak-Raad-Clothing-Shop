from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('dashboard', '0003_about_page'),
    ]

    operations = [
        migrations.CreateModel(
            name='SitePage',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('slug', models.SlugField(allow_unicode=True, help_text='بخش آخر آدرس صفحه؛ فقط حروف، عدد و خط تیره، مثلاً privacy. آدرس نهایی: /fa/p/privacy/', max_length=120, unique=True, verbose_name='نشانی صفحه (slug)')),
                ('title_fa', models.CharField(blank=True, max_length=200, verbose_name='عنوان برگه (فارسی)')),
                ('title_en', models.CharField(blank=True, max_length=200, verbose_name='عنوان برگه (English)')),
                ('title_ar', models.CharField(blank=True, max_length=200, verbose_name='عنوان برگه (العربية)')),
                ('content_fa', models.TextField(blank=True, verbose_name='متن برگه (فارسی)')),
                ('content_en', models.TextField(blank=True, verbose_name='متن برگه (English)')),
                ('content_ar', models.TextField(blank=True, verbose_name='متن برگه (العربية)')),
                ('content_is_html', models.BooleanField(default=False, help_text='روشن: متن به صورت HTML نمایش داده شود. خاموش: متن ساده؛ هر خط خالی یک پاراگراف تازه است.', verbose_name='متن با HTML نوشته شده است')),
                ('hero_image', models.ImageField(blank=True, null=True, upload_to='pages/', verbose_name='تصویر بالای صفحه')),
                ('width', models.CharField(choices=[('narrow', 'باریک (مناسب متن\u200cهای طولانی)'), ('wide', 'تمام عرض')], default='narrow', max_length=10, verbose_name='عرض محتوا')),
                ('show_title_bar', models.BooleanField(default=True, verbose_name='نمایش نوار عنوان و مسیر صفحه')),
                ('meta_description_fa', models.TextField(blank=True, verbose_name='توضیح متا (سئو) (فارسی)')),
                ('meta_description_en', models.TextField(blank=True, verbose_name='توضیح متا (سئو) (English)')),
                ('meta_description_ar', models.TextField(blank=True, verbose_name='توضیح متا (سئو) (العربية)')),
                ('noindex', models.BooleanField(default=False, help_text='روشن: گوگل این برگه را ایندکس نکند و در نقشه سایت هم نیاید.', verbose_name='عدم نمایش در موتورهای جستجو (noindex)')),
                ('order', models.PositiveSmallIntegerField(default=0, verbose_name='ترتیب')),
                ('is_active', models.BooleanField(default=True, verbose_name='منتشر شده')),
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='تاریخ ایجاد')),
                ('updated_at', models.DateTimeField(auto_now=True, verbose_name='آخرین ویرایش')),
            ],
            options={
                'verbose_name': 'برگه',
                'verbose_name_plural': 'برگه\u200cهای سایت',
                'ordering': ['order', 'id'],
            },
        ),
    ]
