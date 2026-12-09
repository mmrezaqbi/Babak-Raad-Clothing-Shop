import django.core.validators
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='Profile',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('phone', models.CharField(blank=True, max_length=20, validators=[django.core.validators.RegexValidator('^\\+?[0-9\\s\\-]{7,20}$', 'شماره تلفن معتبر نیست.')], verbose_name='تلفن همراه')),
                ('email_order_updates', models.BooleanField(default=True, verbose_name='اطلاع‌رسانی وضعیت سفارش')),
                ('email_promotions', models.BooleanField(default=False, verbose_name='پیشنهادها و تخفیف‌ها')),
                ('email_newsletter', models.BooleanField(default=False, verbose_name='خبرنامه')),
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='ایجاد')),
                ('updated_at', models.DateTimeField(auto_now=True, verbose_name='آخرین ویرایش')),
                ('user', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='profile', to=settings.AUTH_USER_MODEL, verbose_name='کاربر')),
            ],
            options={
                'verbose_name': 'پروفایل',
                'verbose_name_plural': 'پروفایل‌ها',
            },
        ),
        migrations.CreateModel(
            name='Address',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('label', models.CharField(help_text='مثلاً خانه یا محل کار', max_length=40, verbose_name='عنوان')),
                ('full_name', models.CharField(max_length=160, verbose_name='نام گیرنده')),
                ('phone', models.CharField(max_length=20, validators=[django.core.validators.RegexValidator('^\\+?[0-9\\s\\-]{7,20}$', 'شماره تلفن معتبر نیست.')], verbose_name='تلفن همراه')),
                ('country', models.CharField(default='IR', max_length=2, verbose_name='کشور')),
                ('province', models.CharField(max_length=80, verbose_name='استان')),
                ('city', models.CharField(max_length=80, verbose_name='شهر')),
                ('address', models.CharField(max_length=255, verbose_name='آدرس')),
                ('address_line2', models.CharField(blank=True, max_length=120, verbose_name='پلاک / واحد')),
                ('postal_code', models.CharField(blank=True, max_length=20, verbose_name='کد پستی')),
                ('is_default', models.BooleanField(default=False, verbose_name='پیش‌فرض')),
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='ایجاد')),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='addresses', to=settings.AUTH_USER_MODEL, verbose_name='کاربر')),
            ],
            options={
                'verbose_name': 'آدرس',
                'verbose_name_plural': 'آدرس‌ها',
                'ordering': ['-is_default', '-created_at', '-pk'],
                'constraints': [models.UniqueConstraint(condition=models.Q(('is_default', True)), fields=('user',), name='accounts_one_default_address_per_user')],
            },
        ),
    ]
