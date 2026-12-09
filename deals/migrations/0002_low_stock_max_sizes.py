import django.core.validators
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('deals', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='dealspagesettings',
            name='low_stock_max_sizes',
            field=models.PositiveSmallIntegerField(
                default=3, validators=[django.core.validators.MaxValueValidator(10)],
                help_text='اگر از سایزهای یک رنگ فقط این تعداد (یا کمتر) موجود باشد، روی کارت‌ها و در صفحهٔ جزئیات محصول نوشته می‌شود کدام سایزها موجودند تا مشتری الکی سایزها را امتحان نکند. ۰ = خاموش.',
                verbose_name='نمایش سایزهای باقی‌مانده هر رنگ (حداکثر تعداد سایز)'),
        ),
    ]
