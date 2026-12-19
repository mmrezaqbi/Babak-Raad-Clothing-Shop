"""Context of the printable 6 x 4 inch address labels (shared by the Django admin and the /panel/ screens)."""
from .models import Order

LABEL_TEMPLATE = "admin/orders/order/address_labels.html"
MAX_LABELS = 100          # one print job; keeps a hand-edited address from rendering thousands of pages


def address_label_context(orders):
    from accounts.account_forms import COUNTRY_NAMES
    from dashboard.models import SiteSettings
    from shop.currency import format_money
    from shop.templatetags.money import localize_digits

    site = SiteSettings.cached()
    labels = []
    for order in list(orders)[:MAX_LABELS]:
        cod = (order.payment_method == Order.PaymentMethod.COD
               and order.payment_status != Order.PaymentStatus.PAID)
        labels.append({
            "order": order,
            "pieces": sum(item.quantity for item in order.items.all()),
            "country_name": "" if order.country == "IR" else str(COUNTRY_NAMES.get(order.country, order.country)),
            "cod_amount": localize_digits(format_money(order.total, order.currency, "fa"), "fa") if cod else "",
            "long_address": len(order.address) + len(order.address_line2) > 110,
        })
    return {
        "labels": labels,
        "sender_name": site.site_name_fa or site.site_name_en or "Babak Raad",
        "sender_address": site.address_fa,
        "sender_phone": site.phone,
    }
