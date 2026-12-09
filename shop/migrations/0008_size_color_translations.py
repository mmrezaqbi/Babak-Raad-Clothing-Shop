from django.db import migrations, models

# Common Persian colour / size names -> (English, Arabic). Only used to pre-fill EMPTY translations
# of existing rows; anything not listed here is left blank and falls back to the Persian name.
COLORS = {
    "مشکی": ("Black", "أسود"), "سفید": ("White", "أبيض"), "قرمز": ("Red", "أحمر"),
    "آبی": ("Blue", "أزرق"), "سبز": ("Green", "أخضر"), "زرد": ("Yellow", "أصفر"),
    "نارنجی": ("Orange", "برتقالي"), "بنفش": ("Purple", "بنفسجي"), "صورتی": ("Pink", "وردي"),
    "قهوهای": ("Brown", "بني"), "طوسی": ("Gray", "رمادي"), "خاکستری": ("Gray", "رمادي"),
    "کرم": ("Cream", "كريمي"), "بژ": ("Beige", "بيج"), "سرمهای": ("Navy", "كحلي"),
    "زرشکی": ("Burgundy", "عنابي"), "نقرهای": ("Silver", "فضي"), "طلایی": ("Gold", "ذهبي"),
    "فیروزهای": ("Turquoise", "فيروزي"), "مسی": ("Copper", "نحاسي"), "خردلی": ("Mustard", "خردلي"),
    "شیری": ("Off-white", "أبيض عاجي"), "نخودی": ("Beige", "بيج"), "لیمویی": ("Lemon yellow", "أصفر ليموني"),
    "آبیروشن": ("Light blue", "أزرق فاتح"), "آبیتیره": ("Dark blue", "أزرق غامق"),
    "سبزتیره": ("Dark green", "أخضر غامق"), "سبززیتونی": ("Olive green", "أخضر زيتوني"),
    "یاسی": ("Lilac", "ليلكي"), "عنابی": ("Burgundy", "عنابي"), "زیتونی": ("Olive", "زيتوني"),
}
SIZES = {
    "فریسایز": ("Free size", "مقاس واحد"), "فری": ("Free size", "مقاس واحد"),
    "تکسایز": ("One size", "مقاس واحد"), "آزاد": ("Free size", "مقاس واحد"),
}


def _key(text):
    text = (text or "").replace("ي", "ی").replace("ك", "ک")
    return "".join(ch for ch in text if ch not in " ‌‏‎")


def prefill(apps, schema_editor):
    for model_name, table in (("Color", COLORS), ("Size", SIZES)):
        Model = apps.get_model("shop", model_name)
        for obj in Model.objects.all():
            pair = table.get(_key(obj.name))
            if not pair:
                continue
            changed = []
            if not obj.name_en:
                obj.name_en = pair[0]; changed.append("name_en")
            if not obj.name_ar:
                obj.name_ar = pair[1]; changed.append("name_ar")
            if changed:
                obj.save(update_fields=changed)


class Migration(migrations.Migration):

    dependencies = [
        ('shop', '0007_language_images'),
    ]

    operations = [
        migrations.AddField(
            model_name='color',
            name='name_ar',
            field=models.CharField(blank=True, max_length=50, verbose_name='نام رنگ (العربية)'),
        ),
        migrations.AddField(
            model_name='color',
            name='name_en',
            field=models.CharField(blank=True, max_length=50, verbose_name='نام رنگ (English)'),
        ),
        migrations.AddField(
            model_name='size',
            name='name_ar',
            field=models.CharField(blank=True, max_length=20, verbose_name='سایز (العربية)'),
        ),
        migrations.AddField(
            model_name='size',
            name='name_en',
            field=models.CharField(blank=True, max_length=20, verbose_name='سایز (English)'),
        ),
        migrations.RunPython(prefill, migrations.RunPython.noop),
    ]
