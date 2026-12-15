from django import forms
from django.core.validators import RegexValidator
from django.utils.translation import gettext_lazy as _

from .models import Order, ShippingMethod
from shop.currency import format_money

# Customer-facing labels. The Order model keeps its Persian verbose names for the admin,
# so the public checkout form and confirmation page translate them here.
STATUS_LABELS = {
    Order.Status.PENDING: _("Pending"),
    Order.Status.PROCESSING: _("Processing"),
    Order.Status.SHIPPED: _("Shipped"),
    Order.Status.DELIVERED: _("Delivered"),
    Order.Status.CANCELLED: _("Cancelled"),
    Order.Status.RETURNED: _("Returned"),
}

PAYMENT_STATUS_LABELS = {
    Order.PaymentStatus.UNPAID: _("Unpaid"),
    Order.PaymentStatus.PAID: _("Paid"),
    Order.PaymentStatus.FAILED: _("Payment failed"),
    Order.PaymentStatus.REFUNDED: _("Refunded"),
}

PAYMENT_METHOD_LABELS = {
    Order.PaymentMethod.ONLINE: _("Online payment"),
    Order.PaymentMethod.CARD_TO_CARD: _("Card to card"),
    Order.PaymentMethod.COD: _("Cash on Delivery"),
}

FIELD_LABELS = {
    "first_name": _("First name"),
    "last_name": _("Last name"),
    "phone": _("Phone number"),
    "email": _("Email"),
    "country": _("Country"),
    "province": _("Province / State"),
    "city": _("City"),
    "address": _("Address"),
    "address_line2": _("Apartment / Unit"),
    "postal_code": _("Postal code"),
    "note": _("Order notes"),
    "payment_method": _("Payment method"),
    "shipping_method": _("Shipping method"),
}


class ShippingMethodChoiceField(forms.ModelChoiceField):
    def __init__(self, *args, currency="IRT", subtotal=0, language="fa", **kwargs):
        self.currency, self.subtotal, self.language = currency, subtotal, language
        super().__init__(*args, **kwargs)

    def label_from_instance(self, obj):
        fee = obj.quote(self.currency, self.subtotal)
        name = obj.translated("name", self.language)
        return f"{name} — {format_money(fee, self.currency, self.language)}" if fee is not None else name


class CheckoutForm(forms.ModelForm):
    class Meta:
        model = Order
        fields = [
            "first_name", "last_name", "phone", "email", "country", "province", "city",
            "address", "address_line2", "postal_code", "note", "shipping_method", "payment_method",
        ]
        widgets = {"note": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, methods=None, gateways=(), shipping_language="fa", shipping_currency="IRT",
                 merchandise_total=0, **kwargs):
        """`methods` / `gateways`: what the settlement settings allow (see PaymentSettings.options)."""
        super().__init__(*args, **kwargs)
        self.shipping_language = (shipping_language or "fa").split("-")[0]
        self.shipping_currency = shipping_currency
        self.merchandise_total = merchandise_total
        eligible = [m for m in ShippingMethod.objects.prefetch_related("rates")
                    if m.eligible(self.shipping_language, shipping_currency)]
        self.fields["shipping_method"] = ShippingMethodChoiceField(
            queryset=ShippingMethod.objects.filter(pk__in=[m.pk for m in eligible]), required=False,
            currency=shipping_currency, subtotal=merchandise_total, language=self.shipping_language,
            label=_("Shipping method"),
        )
        self.shipping_options = [
            {"method": m, "name": m.translated("name", self.shipping_language),
             "description": m.translated("description", self.shipping_language),
             "delivery_time": m.translated("delivery_time", self.shipping_language),
             "fee": m.quote(shipping_currency, merchandise_total)} for m in eligible
        ]
        if eligible:
            self.initial.setdefault("shipping_method", eligible[0].pk)
        if Order.PaymentMethod.ONLINE in (methods or ()) and len(gateways) > 1:
            self.fields["gateway"] = forms.ChoiceField(
                label=_("Payment gateway (for online payment)"), required=False,
                choices=[(str(g.pk), g.customer_name) for g in gateways], widget=forms.Select,
            )
        for name, field in self.fields.items():
            css = "form-select" if isinstance(field.widget, forms.Select) else "form-control"
            field.widget.attrs.setdefault("class", css)
            if name in FIELD_LABELS:
                field.label = FIELD_LABELS[name]
        self.fields["payment_method"].choices = [
            (value, PAYMENT_METHOD_LABELS.get(value, label)) for value, label in self.fields["payment_method"].choices
            if methods is None or value in methods
        ]
        if methods:
            self.initial["payment_method"] = methods[0]
        # Same pattern as Order.phone, but with a translated message.
        phone = self.fields["phone"]
        phone.validators = [v for v in phone.validators if not isinstance(v, RegexValidator)] + [
            RegexValidator(r"^\+?[0-9\s\-]{7,20}$", _("Enter a valid phone number.")),
        ]

    def clean_country(self):
        return (self.cleaned_data["country"] or "").strip().upper()

    def clean_shipping_method(self):
        method = self.cleaned_data.get("shipping_method")
        if method is None:
            method = self.fields["shipping_method"].queryset.first()
        if method is None:
            raise forms.ValidationError(_("No shipping method is available for this currency and language."))
        country = (self.cleaned_data.get("country") or "").strip().upper()
        if not method.eligible(self.shipping_language, self.shipping_currency, country):
            raise forms.ValidationError(_("This shipping method is not available for the selected destination."))
        if method.quote(self.shipping_currency, self.merchandise_total) is None:
            raise forms.ValidationError(_("This shipping method has no price for the selected currency."))
        return method
