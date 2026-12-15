"""
Currencies of the shop. Prices are entered by hand for every currency (no exchange rates).

Toman (IRT) is the base currency and lives on Product.price / Product.special_price;
every other currency has its own ProductPrice row.
"""
from decimal import ROUND_HALF_UP, Decimal

BASE_CURRENCY = "IRT"

# code -> (Persian name for the admin, number of decimal places)
CURRENCIES = {
    "IRT": ("تومان", 0),
    "USD": ("دلار آمریکا", 2),
    "OMR": ("ریال عمان", 3),
    "IQD": ("دینار عراق", 0),
    "KWD": ("دینار کویت", 3),
    "BHD": ("دینار بحرین", 3),
    "JOD": ("دینار اردن", 3),
}

# The first currency of each language is its default.
LANGUAGE_CURRENCIES = {
    "fa": ("IRT",),
    "en": ("USD",),
    "ar": ("OMR", "IQD", "KWD", "BHD", "JOD"),
}

FOREIGN_CURRENCY_CHOICES = [(code, name) for code, (name, _) in CURRENCIES.items() if code != BASE_CURRENCY]


def choose_currency(language, requested=None):
    """The visitor's pick if this language offers it, otherwise the language's default."""
    offered = LANGUAGE_CURRENCIES.get((language or "").split("-")[0], (BASE_CURRENCY,))
    return requested if requested in offered else offered[0]


SESSION_KEY = "currency"


def get_currency(request):
    """The currency this request sees: depends on the page language and the visitor's pick."""
    session = getattr(request, "session", None)
    picked = session.get(SESSION_KEY) if session is not None else None
    return choose_currency(getattr(request, "LANGUAGE_CODE", None), picked)


# Short label per interface language.
LABELS = {
    "IRT": {"fa": "تومان", "en": "Toman", "ar": "تومان"},
    "USD": {"fa": "دلار", "en": "USD", "ar": "دولار"},
    "OMR": {"fa": "ریال عمان", "en": "OMR", "ar": "ريال عماني"},
    "IQD": {"fa": "دینار عراق", "en": "IQD", "ar": "دينار عراقي"},
    "KWD": {"fa": "دینار کویت", "en": "KWD", "ar": "دينار كويتي"},
    "BHD": {"fa": "دینار بحرین", "en": "BHD", "ar": "دينار بحريني"},
    "JOD": {"fa": "دینار اردن", "en": "JOD", "ar": "دينار أردني"},
}


def label(currency, language):
    names = LABELS[currency]
    return names.get((language or "").split("-")[0], names["en"])


def format_money(amount, currency, language):
    number = f"{quantize(amount, currency):,.{CURRENCIES[currency][1]}f}"
    return f"{number} {label(currency, language)}"


def quantize(amount, currency):
    """Round an amount to the currency's decimal places."""
    amount = amount if isinstance(amount, Decimal) else Decimal(str(amount))
    step = Decimal(1).scaleb(-CURRENCIES[currency][1])
    return amount.quantize(step, rounding=ROUND_HALF_UP)


def fits_precision(amount, currency):
    return amount == quantize(amount, currency)
