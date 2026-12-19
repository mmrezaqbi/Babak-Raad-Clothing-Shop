from django.contrib import admin
from django.contrib.admin.utils import unquote
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import render
from django.urls import path, reverse
from django.utils.html import format_html

from .labels import LABEL_TEMPLATE, address_label_context
from .models import Order, OrderItem, ShippingMethod, ShippingRate, SourceRule, TrafficSource


class SourceRuleInline(admin.TabularInline):
    model = SourceRule
    extra = 1


class ShippingRateInline(admin.TabularInline):
    model = ShippingRate
    extra = 1


@admin.register(ShippingMethod)
class ShippingMethodAdmin(admin.ModelAdmin):
    list_display = ("name", "countries", "is_active", "order")
    list_filter = ("is_active",)
    search_fields = ("name", "name_en", "name_ar", "countries")
    list_editable = ("is_active", "order")
    inlines = (ShippingRateInline,)


@admin.register(TrafficSource)
class TrafficSourceAdmin(admin.ModelAdmin):
    list_display = ("name", "key", "channel", "is_active", "order")
    list_editable = ("is_active", "order")
    list_filter = ("channel", "is_active")
    search_fields = ("name", "key")
    inlines = [SourceRuleInline]


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    autocomplete_fields = ("product",)
    fields = ("product", "variant", "product_name", "sku", "size_name", "color_name", "unit_price", "original_unit_price", "quantity")

    def _locked(self, obj):
        return obj is not None and obj.created_via == Order.CreatedVia.WEBSITE

    def get_readonly_fields(self, request, obj=None):
        return self.fields if self._locked(obj) else ()

    def has_add_permission(self, request, obj=None):
        return not self._locked(obj)

    def has_delete_permission(self, request, obj=None):
        return not self._locked(obj)


ATTRIBUTION_FIELDS = (
    "channel", "source_raw", "medium", "campaign", "term", "content",
    "referrer_host", "landing_page", "click_id_type", "click_id",
    "first_source", "first_channel", "first_campaign", "first_landing_page", "first_touch_at",
)


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("number", "full_name", "phone", "total", "currency", "status", "payment_status", "source", "channel", "created_at", "print_address_link")
    list_filter = ("currency", "status", "payment_status", "payment_method", "channel", "source", "first_channel", "created_via", "created_at")
    search_fields = ("number", "first_name", "last_name", "phone", "email", "campaign")
    date_hierarchy = "created_at"
    inlines = [OrderItemInline]
    actions = ["mark_paid", "mark_shipped", "cancel_orders", "print_address_labels"]
    change_form_template = "admin/orders/order/change_form.html"
    fieldsets = (
        ("سفارش", {"fields": ("number", "created_via", "user", "status", "payment_status", "payment_method", "paid_at")}),
        ("مشتری و ارسال", {"fields": ("first_name", "last_name", "phone", "email", "country", "province", "city", "address", "address_line2", "postal_code", "note", "shipping_method", "shipping_method_name", "shipping_delivery_time", "tracking_number", "tracking_url", "shipped_at")}),
        ("مبالغ", {"fields": ("currency", "subtotal", "discount_total", "shipping_cost", "total")}),
        ("منبع ورود (آخرین تماس)", {"fields": ("source",) + ATTRIBUTION_FIELDS[:10]}),
        ("منبع ورود (اولین تماس)", {"fields": ATTRIBUTION_FIELDS[10:]}),
    )

    def get_readonly_fields(self, request, obj=None):
        always = ["number", "created_at"]
        if obj is not None and obj.status in Order.EXCLUDED_FROM_REVENUE:
            always = always + ["status"]  # cancelled/returned orders are final (stock was returned)
        if obj is None:  # manual order: admin may set the source by hand
            return always + ["created_via", "subtotal", "discount_total", "total"]
        if obj.created_via == Order.CreatedVia.WEBSITE:
            return always + ["created_via", "currency", "source", "subtotal", "discount_total", "shipping_cost", "total",
                             "shipping_method", "shipping_method_name", "shipping_delivery_time", *ATTRIBUTION_FIELDS]
        # the currency is fixed once the order exists: its line prices are in it
        return always + ["created_via", "currency", "subtotal", "discount_total", "total"]

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_via = Order.CreatedVia.ADMIN
        super().save_model(request, obj, form, change)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        order = form.instance
        if order.created_via == Order.CreatedVia.ADMIN:
            order.recalculate_totals()

    @admin.action(description="علامت‌گذاری به‌عنوان پرداخت‌شده")
    def mark_paid(self, request, queryset):
        for order in queryset.exclude(payment_status=Order.PaymentStatus.PAID):
            order.payment_status = Order.PaymentStatus.PAID
            if order.status == Order.Status.PENDING:
                order.status = Order.Status.PROCESSING
            order.save()

    @admin.action(description="لغو سفارش و بازگرداندن موجودی")
    def cancel_orders(self, request, queryset):
        for order in queryset.exclude(status__in=Order.EXCLUDED_FROM_REVENUE):
            order.status = Order.Status.CANCELLED
            order.save()  # Order.save() returns the reserved stock

    @admin.action(description="علامت‌گذاری به‌عنوان ارسال‌شده")
    def mark_shipped(self, request, queryset):
        # A cancelled / returned order has already given its stock back and must not come back to life here.
        for order in queryset.exclude(status__in=Order.EXCLUDED_FROM_REVENUE):
            order.status = Order.Status.SHIPPED
            order.save()

    # --- Address labels (6 x 4 inch) ---------------------------------------------------------------

    def get_urls(self):
        info = self.opts.app_label, self.opts.model_name
        custom = [
            path("<path:object_id>/print-address/", self.admin_site.admin_view(self.print_address_view),
                 name="%s_%s_print_address" % info),
        ]
        return custom + super().get_urls()      # before the catch-all "<object_id>/" route

    @admin.display(description="چاپ آدرس")
    def print_address_link(self, obj):
        url = reverse("admin:%s_%s_print_address" % (self.opts.app_label, self.opts.model_name), args=[obj.pk])
        return format_html('<a href="{}" target="_blank" rel="noopener">🖨️ چاپ</a>', url)

    def print_address_view(self, request, object_id):
        order = self.get_object(request, unquote(object_id))
        if order is None:
            raise Http404
        if not self.has_view_permission(request, order):
            raise PermissionDenied
        return self._address_labels_response(request, [order])

    @admin.action(description="چاپ آدرس (برچسب ۶×۴ اینچ)", permissions=["view"])
    def print_address_labels(self, request, queryset):
        return self._address_labels_response(request, list(queryset.prefetch_related("items").order_by("created_at")))

    def _address_labels_response(self, request, orders):
        """One 6x4 in page per order, printed from the browser (window.print)."""
        context = {**self.admin_site.each_context(request), "title": "چاپ آدرس", **address_label_context(orders)}
        return render(request, LABEL_TEMPLATE, context)
