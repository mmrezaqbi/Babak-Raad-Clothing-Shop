from django.db import migrations

# (key, name, channel, [(match_type, pattern), ...])
SOURCES = [
    ("direct", "مستقیم", "direct", []),
    ("other", "سایر", "other", []),
    ("google", "گوگل", "organic_search", [
        ("utm_source", "google"), ("referrer_host", "google.*"), ("referrer_host", "*.google.*"),
        ("click_id", "gclid"), ("click_id", "wbraid"), ("click_id", "gbraid")]),
    ("bing", "بینگ", "organic_search", [
        ("utm_source", "bing"), ("referrer_host", "bing.com"), ("referrer_host", "*.bing.com"), ("click_id", "msclkid")]),
    ("yandex", "یاندکس", "organic_search", [
        ("utm_source", "yandex"), ("referrer_host", "yandex.*"), ("referrer_host", "*.yandex.*"), ("click_id", "yclid")]),
    ("instagram", "اینستاگرام", "social", [
        ("utm_source", "instagram"), ("utm_source", "ig"), ("utm_source", "insta"),
        ("referrer_host", "instagram.com"), ("referrer_host", "*.instagram.com"), ("click_id", "igshid")]),
    ("facebook", "فیسبوک", "social", [
        ("utm_source", "facebook"), ("utm_source", "fb"),
        ("referrer_host", "facebook.com"), ("referrer_host", "*.facebook.com"), ("referrer_host", "fb.com"),
        ("click_id", "fbclid")]),
    ("tiktok", "تیک‌تاک", "social", [
        ("utm_source", "tiktok"), ("referrer_host", "tiktok.com"), ("referrer_host", "*.tiktok.com"), ("click_id", "ttclid")]),
    ("youtube", "یوتیوب", "social", [
        ("utm_source", "youtube"), ("referrer_host", "youtube.com"), ("referrer_host", "*.youtube.com"), ("referrer_host", "youtu.be")]),
    ("aparat", "آپارات", "social", [
        ("utm_source", "aparat"), ("referrer_host", "aparat.com"), ("referrer_host", "*.aparat.com")]),
    ("twitter", "ایکس (توییتر)", "social", [
        ("utm_source", "twitter"), ("utm_source", "x"),
        ("referrer_host", "twitter.com"), ("referrer_host", "*.twitter.com"), ("referrer_host", "t.co"), ("referrer_host", "x.com")]),
    ("pinterest", "پینترست", "social", [
        ("utm_source", "pinterest"), ("referrer_host", "pinterest.*"), ("referrer_host", "*.pinterest.*")]),
    ("linkedin", "لینکدین", "social", [
        ("utm_source", "linkedin"), ("referrer_host", "linkedin.com"), ("referrer_host", "*.linkedin.com"), ("referrer_host", "lnkd.in")]),
    ("telegram", "تلگرام", "messaging", [
        ("utm_source", "telegram"), ("utm_source", "tg"),
        ("referrer_host", "t.me"), ("referrer_host", "telegram.org"), ("referrer_host", "*.telegram.org")]),
    ("whatsapp", "واتس‌اپ", "messaging", [
        ("utm_source", "whatsapp"), ("utm_source", "wa"),
        ("referrer_host", "wa.me"), ("referrer_host", "whatsapp.com"), ("referrer_host", "*.whatsapp.com")]),
    ("sms", "پیامک", "messaging", [("utm_source", "sms")]),
    ("torob", "ترب", "price_comparison", [
        ("utm_source", "torob"), ("referrer_host", "torob.com"), ("referrer_host", "*.torob.com")]),
    ("emalls", "ایمالز", "price_comparison", [
        ("utm_source", "emalls"), ("referrer_host", "emalls.ir"), ("referrer_host", "*.emalls.ir")]),
    ("divar", "دیوار", "marketplace", [
        ("utm_source", "divar"), ("referrer_host", "divar.ir"), ("referrer_host", "*.divar.ir")]),
    ("email", "ایمیل", "email", [("utm_source", "email"), ("utm_source", "newsletter")]),
    # Manual orders entered by staff (no automatic rules)
    ("phone", "تماس تلفنی", "offline", []),
    ("instagram_dm", "دایرکت اینستاگرام", "offline", []),
    ("telegram_dm", "پیام تلگرام", "offline", []),
    ("in_store", "حضوری", "offline", []),
]


def seed(apps, schema_editor):
    TrafficSource = apps.get_model("orders", "TrafficSource")
    SourceRule = apps.get_model("orders", "SourceRule")
    for position, (key, name, channel, rules) in enumerate(SOURCES):
        source, _ = TrafficSource.objects.get_or_create(
            key=key, defaults={"name": name, "channel": channel, "order": position})
        for n, (match_type, pattern) in enumerate(rules):
            SourceRule.objects.get_or_create(
                source=source, match_type=match_type, pattern=pattern, defaults={"order": n})


class Migration(migrations.Migration):
    dependencies = [("orders", "0001_initial")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
