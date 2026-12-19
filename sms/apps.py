from django.apps import AppConfig


class SmsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "sms"
    verbose_name = "پیامک"

    def ready(self):
        from . import signals  # noqa: F401  (order events -> customer SMS)
