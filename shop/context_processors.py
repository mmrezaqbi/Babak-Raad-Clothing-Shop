from django.utils.translation import get_language

from .currency import LANGUAGE_CURRENCIES, get_currency, label


def currency(request):
    """`currency` and the choices offered by the page language."""
    language = (getattr(request, "LANGUAGE_CODE", None) or get_language() or "").split("-")[0]
    return {
        "currency": get_currency(request),
        "currency_options": [(c, label(c, language)) for c in LANGUAGE_CURRENCIES.get(language, ())],
    }
