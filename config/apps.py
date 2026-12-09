from django.contrib.admin.apps import AdminConfig


class BabakAdminConfig(AdminConfig):
    default_site = "config.admin_site.BabakAdminSite"
