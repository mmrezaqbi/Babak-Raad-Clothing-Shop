from django.apps import AppConfig


class AccountsConfig(AppConfig):
    name = "accounts"
    verbose_name = "حساب کاربری"

    def ready(self):
        from . import throttle  # noqa: F401  (records successful logins)
