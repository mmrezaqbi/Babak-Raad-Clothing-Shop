from django.contrib import admin

from .models import DealsPageSettings


@admin.register(DealsPageSettings)
class DealsPageSettingsAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return not DealsPageSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False
