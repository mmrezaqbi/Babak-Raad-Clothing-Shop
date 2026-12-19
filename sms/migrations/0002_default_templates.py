from django.db import migrations

DEFAULTS = [
    ("order_placed", "{name} عزیز، سفارش شما با شمارهٔ {number} ثبت شد. مبلغ: {total}. {site}"),
    ("order_paid", "{name} عزیز، پرداخت سفارش {number} با موفقیت انجام شد. سپاس از خرید شما. {site}"),
    ("order_processing", "{name} عزیز، سفارش {number} در حال آماده‌سازی است. {site}"),
    ("order_shipped", "{name} عزیز، سفارش {number} ارسال شد. کد رهگیری: {tracking} {site}"),
    ("order_delivered", "{name} عزیز، سفارش {number} تحویل داده شد. از خرید شما سپاسگزاریم. {site}"),
    ("order_cancelled", "{name} عزیز، سفارش {number} لغو شد. {site}"),
    ("admin_new_order", "سفارش جدید {number} از {full_name} ({city}) - {total}"),
]


def add_defaults(apps, schema_editor):
    SmsTemplate = apps.get_model("sms", "SmsTemplate")
    for event, text in DEFAULTS:
        SmsTemplate.objects.get_or_create(event=event, defaults={"text": text})


class Migration(migrations.Migration):
    dependencies = [("sms", "0001_initial")]
    operations = [migrations.RunPython(add_defaults, migrations.RunPython.noop)]
