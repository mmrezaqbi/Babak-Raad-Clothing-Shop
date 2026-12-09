import django.core.validators
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('dashboard', '0002_reviews'),
    ]

    operations = [
        migrations.CreateModel(
            name='AboutPage',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('badge_fa', models.CharField(blank=True, max_length=60, verbose_name='برچسب بالای عنوان (فارسی)')),
                ('badge_en', models.CharField(blank=True, max_length=60, verbose_name='برچسب بالای عنوان (English)')),
                ('badge_ar', models.CharField(blank=True, max_length=60, verbose_name='برچسب بالای عنوان (العربية)')),
                ('title_fa', models.CharField(blank=True, max_length=200, verbose_name='عنوان اصلی (فارسی)')),
                ('title_en', models.CharField(blank=True, max_length=200, verbose_name='عنوان اصلی (English)')),
                ('title_ar', models.CharField(blank=True, max_length=200, verbose_name='عنوان اصلی (العربية)')),
                ('description_fa', models.TextField(blank=True, verbose_name='توضیح کوتاه زیر عنوان (فارسی)')),
                ('description_en', models.TextField(blank=True, verbose_name='توضیح کوتاه زیر عنوان (English)')),
                ('description_ar', models.TextField(blank=True, verbose_name='توضیح کوتاه زیر عنوان (العربية)')),
                ('text_fa', models.TextField(blank=True, help_text='پاراگراف\u200cها را با یک خط خالی از هم جدا کنید.', verbose_name='متن اصلی (فارسی)')),
                ('text_en', models.TextField(blank=True, help_text='پاراگراف\u200cها را با یک خط خالی از هم جدا کنید.', verbose_name='متن اصلی (English)')),
                ('text_ar', models.TextField(blank=True, help_text='پاراگراف\u200cها را با یک خط خالی از هم جدا کنید.', verbose_name='متن اصلی (العربية)')),
                ('show_features', models.BooleanField(default=True, verbose_name='نمایش بخش ویژگی\u200cها')),
                ('video_image', models.ImageField(blank=True, null=True, upload_to='about/', verbose_name='تصویر بخش ویدیو')),
                ('video_url', models.URLField(blank=True, help_text='اختیاری. لینک یوتیوب، ویمیو یا فایل ویدیو. خالی = دکمهٔ پخش نمایش داده نمی\u200cشود.', verbose_name='آدرس ویدیو')),
                ('show_video', models.BooleanField(default=True, verbose_name='نمایش بخش ویدیو')),
                ('show_stats', models.BooleanField(default=True, verbose_name='نمایش بخش آمار')),
                ('show_testimonials', models.BooleanField(default=True, verbose_name='نمایش نظرات مشتریان')),
                ('meta_description_fa', models.TextField(blank=True, verbose_name='توضیح متا (سئو) (فارسی)')),
                ('meta_description_en', models.TextField(blank=True, verbose_name='توضیح متا (سئو) (English)')),
                ('meta_description_ar', models.TextField(blank=True, verbose_name='توضیح متا (سئو) (العربية)')),
                ('updated_at', models.DateTimeField(auto_now=True, verbose_name='آخرین ویرایش')),
            ],
            options={
                'verbose_name': 'صفحهٔ درباره ما',
                'verbose_name_plural': 'صفحهٔ درباره ما',
            },
        ),
        migrations.CreateModel(
            name='AboutFeature',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('icon', models.CharField(default='bi-star', help_text='نام آیکون Bootstrap Icons، مثل bi-bullseye یا bi-truck (فهرست: icons.getbootstrap.com)', max_length=40, validators=[django.core.validators.RegexValidator('^bi-[a-z0-9-]+$', 'آیکون باید با bi- شروع شود، مثل bi-star')], verbose_name='آیکون')),
                ('title_fa', models.CharField(blank=True, max_length=100, verbose_name='عنوان (فارسی)')),
                ('title_en', models.CharField(blank=True, max_length=100, verbose_name='عنوان (English)')),
                ('title_ar', models.CharField(blank=True, max_length=100, verbose_name='عنوان (العربية)')),
                ('text_fa', models.TextField(blank=True, verbose_name='توضیح (فارسی)')),
                ('text_en', models.TextField(blank=True, verbose_name='توضیح (English)')),
                ('text_ar', models.TextField(blank=True, verbose_name='توضیح (العربية)')),
                ('url', models.CharField(blank=True, help_text='اختیاری. آدرس کامل، مسیر مثل /fa/cart/ یا نام URL مثل cart:detail', max_length=300, verbose_name='آدرس لینک')),
                ('order', models.PositiveSmallIntegerField(default=0, verbose_name='ترتیب')),
                ('is_active', models.BooleanField(default=True, verbose_name='فعال')),
                ('page', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='features', to='dashboard.aboutpage', verbose_name='صفحه')),
            ],
            options={
                'verbose_name': 'ویژگی',
                'verbose_name_plural': 'ویژگی\u200cها',
                'ordering': ['order', 'id'],
            },
        ),
        migrations.CreateModel(
            name='AboutStat',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('icon', models.CharField(default='bi-star', help_text='نام آیکون Bootstrap Icons، مثل bi-bullseye یا bi-truck (فهرست: icons.getbootstrap.com)', max_length=40, validators=[django.core.validators.RegexValidator('^bi-[a-z0-9-]+$', 'آیکون باید با bi- شروع شود، مثل bi-star')], verbose_name='آیکون')),
                ('number', models.PositiveIntegerField(default=0, verbose_name='عدد')),
                ('label_fa', models.CharField(blank=True, max_length=80, verbose_name='عنوان آمار (فارسی)')),
                ('label_en', models.CharField(blank=True, max_length=80, verbose_name='عنوان آمار (English)')),
                ('label_ar', models.CharField(blank=True, max_length=80, verbose_name='عنوان آمار (العربية)')),
                ('note_fa', models.CharField(blank=True, max_length=120, verbose_name='توضیح زیر عنوان (فارسی)')),
                ('note_en', models.CharField(blank=True, max_length=120, verbose_name='توضیح زیر عنوان (English)')),
                ('note_ar', models.CharField(blank=True, max_length=120, verbose_name='توضیح زیر عنوان (العربية)')),
                ('order', models.PositiveSmallIntegerField(default=0, verbose_name='ترتیب')),
                ('is_active', models.BooleanField(default=True, verbose_name='فعال')),
                ('page', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='stats', to='dashboard.aboutpage', verbose_name='صفحه')),
            ],
            options={
                'verbose_name': 'آمار',
                'verbose_name_plural': 'آمارها',
                'ordering': ['order', 'id'],
            },
        ),
        migrations.CreateModel(
            name='AboutTestimonial',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=100, verbose_name='نام')),
                ('position_fa', models.CharField(blank=True, max_length=100, verbose_name='سمت یا توضیح (فارسی)')),
                ('position_en', models.CharField(blank=True, max_length=100, verbose_name='سمت یا توضیح (English)')),
                ('position_ar', models.CharField(blank=True, max_length=100, verbose_name='سمت یا توضیح (العربية)')),
                ('text_fa', models.TextField(blank=True, verbose_name='متن نظر (فارسی)')),
                ('text_en', models.TextField(blank=True, verbose_name='متن نظر (English)')),
                ('text_ar', models.TextField(blank=True, verbose_name='متن نظر (العربية)')),
                ('photo', models.ImageField(blank=True, null=True, upload_to='about/people/', verbose_name='عکس')),
                ('highlight', models.BooleanField(default=False, verbose_name='برجسته')),
                ('order', models.PositiveSmallIntegerField(default=0, verbose_name='ترتیب')),
                ('is_active', models.BooleanField(default=True, verbose_name='فعال')),
                ('page', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='testimonials', to='dashboard.aboutpage', verbose_name='صفحه')),
            ],
            options={
                'verbose_name': 'نظر مشتری',
                'verbose_name_plural': 'نظرات مشتریان',
                'ordering': ['order', 'id'],
            },
        ),
    ]
