from django import template
from django.utils.translation import get_language

from ..currency import format_money

register = template.Library()

# Persian (fa) and Arabic-Indic (ar) digits + their thousands / decimal separators
_DIGITS = {
    "fa": ("۰۱۲۳۴۵۶۷۸۹", "٬", "٫"),
    "ar": ("٠١٢٣٤٥٦٧٨٩", "٬", "٫"),
}
NBSP = "\u00a0"


def localize_digits(text, language):
    """'1,250,000' -> '۱٬۲۵۰٬۰۰۰' for fa/ar. Other languages are returned unchanged."""
    spec = _DIGITS.get((language or "").split("-")[0])
    if not spec:
        return text
    digits, thousands, decimal = spec
    table = {ord(str(i)): digits[i] for i in range(10)}
    table[ord(",")] = thousands
    table[ord(".")] = decimal
    return text.translate(table)


@register.filter
def localdigits(value):
    """{{ cart.count|localdigits }} - any number/text, digits follow the page language."""
    if value is None:
        return ""
    return localize_digits(str(value), get_language())


@register.filter
def money(amount, currency):
    """{{ order.total|money:order.currency }}

    The number and the currency name are joined with non-breaking spaces so a price never breaks
    over two lines, and the digits follow the page language (fa / ar)."""
    if amount is None or amount == "":
        return ""
    language = get_language()
    text = format_money(amount, currency, language)
    return localize_digits(text, language).replace(" ", NBSP)
