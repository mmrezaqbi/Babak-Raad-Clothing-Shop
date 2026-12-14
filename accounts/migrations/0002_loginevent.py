from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [("accounts", "0001_initial")]

    operations = [
        migrations.CreateModel(
            name="LoginEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("identifier", models.CharField(max_length=254, verbose_name="نام کاربری / ایمیل")),
                ("ip", models.GenericIPAddressField(blank=True, null=True, verbose_name="IP")),
                ("success", models.BooleanField(default=False, verbose_name="موفق")),
                ("path", models.CharField(blank=True, max_length=200, verbose_name="صفحهٔ ورود")),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True, verbose_name="زمان")),
            ],
            options={
                "verbose_name": "رویداد ورود",
                "verbose_name_plural": "رویدادهای ورود",
                "ordering": ["-created_at", "-pk"],
                "indexes": [
                    models.Index(fields=["identifier", "created_at"], name="login_identifier_idx"),
                    models.Index(fields=["ip", "created_at"], name="login_ip_idx"),
                ],
            },
        ),
    ]
