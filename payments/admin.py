from django.contrib import admin

from .forms import GatewayAdminForm
from .models import PaymentGateway, PaymentSettings, PaymentTransaction
from .services import process_callback


class SuperuserOnly(admin.ModelAdmin):
    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser


@admin.register(PaymentSettings)
class PaymentSettingsAdmin(SuperuserOnly):
    def has_add_permission(self, request):
        return super().has_add_permission(request) and not PaymentSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(PaymentGateway)
class PaymentGatewayAdmin(SuperuserOnly):
    form = GatewayAdminForm
    list_display = ("display_name", "provider", "is_active", "sandbox", "order")


@admin.register(PaymentTransaction)
class PaymentTransactionAdmin(SuperuserOnly):
    list_display = ("order", "provider", "amount", "status", "ref_id", "created_at")
    list_filter = ("status", "provider", "sandbox")
    search_fields = ("order__number", "ref_id", "authority")
    actions = ["reverify"]

    def get_readonly_fields(self, request, obj=None):
        return [f.name for f in self.model._meta.fields if f.name != "admin_note"]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.action(description="بررسی مجدد پرداخت‌های نامشخص نزد درگاه")
    def reverify(self, request, queryset):
        results = [process_callback(tx) for tx in queryset.filter(status__in=("unknown", "verifying"))]
        paid = sum(tx.status == "paid" for tx in results)
        self.message_user(request, f"{len(results)} تراکنش بررسی شد؛ {paid} مورد موفق بود.")
