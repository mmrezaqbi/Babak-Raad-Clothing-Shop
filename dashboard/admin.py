import json

from django.contrib import admin
from django.contrib.admin.models import LogEntry


@admin.register(LogEntry)
class LogEntryAdmin(admin.ModelAdmin):
    """The change history of the panel and of /admin/: superusers can read it, nobody can edit it."""
    list_display = ("action_time", "user", "content_type", "object_repr", "action_flag", "changes")
    list_filter = ("action_flag", "content_type")
    search_fields = ("object_repr", "user__username", "change_message")
    fields = ("action_time", "user", "content_type", "object_id", "object_repr", "action_flag", "changes",
              "previous_values")
    readonly_fields = fields

    @admin.display(description="changes")
    def changes(self, obj):
        return obj.get_change_message()

    @admin.display(description="previous values")
    def previous_values(self, obj):
        try:
            parts = json.loads(obj.change_message or "[]")
        except ValueError:
            return ""
        return "\n\n".join(f"{name}:\n{value}" for part in parts if isinstance(part, dict)
                           for name, value in part.get("previous", {}).items())

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
