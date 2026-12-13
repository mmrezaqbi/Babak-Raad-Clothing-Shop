from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="SyncNonce",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("nonce", models.CharField(max_length=32, unique=True)),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
            ],
        ),
        migrations.CreateModel(
            name="SyncLog",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="زمان")),
                ("ip_address", models.GenericIPAddressField(blank=True, null=True, verbose_name="آدرس IP")),
                ("dry_run", models.BooleanField(default=False, verbose_name="آزمایشی")),
                ("received", models.PositiveIntegerField(default=0, verbose_name="دریافتی")),
                ("updated", models.PositiveIntegerField(default=0, verbose_name="به‌روز شده")),
                ("created", models.PositiveIntegerField(default=0, verbose_name="ترکیب ساخته‌شده")),
                ("unmatched", models.PositiveIntegerField(default=0, verbose_name="پیدا نشده")),
                ("details", models.JSONField(blank=True, default=dict, verbose_name="جزئیات")),
            ],
            options={
                "verbose_name": "گزارش همگام‌سازی انبار",
                "verbose_name_plural": "گزارش‌های همگام‌سازی انبار",
                "ordering": ["-id"],
            },
        ),
    ]
