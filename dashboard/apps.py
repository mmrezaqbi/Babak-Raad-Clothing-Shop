from django.apps import AppConfig


class DashboardConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "dashboard"
    verbose_name = "پنل مدیریت"

    def ready(self):
        from django.apps import apps

        from config.uploads import protect_file_fields
        protect_file_fields(apps.get_models())
