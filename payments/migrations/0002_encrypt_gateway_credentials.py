"""Gateway credentials become encrypted at rest; rows saved before this migration are encrypted here."""
from django.db import migrations

import payments.fields

FIELDS = {
    "merchant_id": ("مرچنت کد / کد پذیرنده / پین", 200),
    "api_key": ("کلید API / توکن", 1000),
    "terminal_id": ("شماره ترمینال", 50),
    "username": ("نام کاربری", 100),
    "password": ("رمز عبور", 200),
}


def encrypt_existing(apps, schema_editor):
    Gateway = apps.get_model("payments", "PaymentGateway")
    for gateway in Gateway.objects.using(schema_editor.connection.alias).all():
        gateway.save(update_fields=list(FIELDS))     # loading keeps legacy plain text, saving encrypts it


def decrypt_existing(apps, schema_editor):
    """Reverse: write plain text again (the old code cannot read encrypted values)."""
    Gateway = apps.get_model("payments", "PaymentGateway")
    connection = schema_editor.connection
    table = connection.ops.quote_name(Gateway._meta.db_table)
    columns = ", ".join(f"{connection.ops.quote_name(name)} = %s" for name in FIELDS)
    for gateway in Gateway.objects.using(connection.alias).all():
        values = [getattr(gateway, name) for name in FIELDS]
        if any(hasattr(v, "raw") for v in values):
            raise RuntimeError(f"Gateway {gateway.pk} cannot be decrypted with the current keys.")
        with connection.cursor() as cursor:
            cursor.execute(f"UPDATE {table} SET {columns} WHERE id = %s", [*values, gateway.pk])


class Migration(migrations.Migration):
    atomic = True

    dependencies = [("payments", "0001_initial")]

    operations = [
        *[migrations.AlterField(
            model_name="paymentgateway", name=name,
            field=payments.fields.EncryptedCharField(blank=True, max_length=length, verbose_name=label),
        ) for name, (label, length) in FIELDS.items()],
        migrations.RunPython(encrypt_existing, decrypt_existing),
    ]
