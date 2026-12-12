from django import template

from shop.currency import BASE_CURRENCY, get_currency

from ..megamenu import get_menu_data

register = template.Library()


@register.simple_tag(takes_context=True)
def megamenu(context, menu):
    """{% megamenu item.mega_menu as mm %}: the content of a header mega menu, or None when it has nothing to show."""
    if menu is None:
        return None
    request = context.get("request")
    currency = get_currency(request) if request is not None else BASE_CURRENCY
    return get_menu_data(menu, currency)
