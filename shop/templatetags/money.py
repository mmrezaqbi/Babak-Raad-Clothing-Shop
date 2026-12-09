from django import template
from django.utils.translation import get_language

from ..currency import format_money

register = template.Library()


@register.filter
def money(amount, currency):
    """{{ order.total|money:order.currency }}"""
    if amount is None or amount == "":
        return ""
    return format_money(amount, currency, get_language())
