from django.contrib import admin

from .models import PageView


@admin.register(PageView)
class PageViewAdmin(admin.ModelAdmin):
    list_display = ("created_at", "path", "language", "device", "browser", "referrer_host", "utm_source")
    list_filter = ("language", "device", "browser")
    search_fields = ("path", "referrer_host", "utm_source")
    date_hierarchy = "created_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
