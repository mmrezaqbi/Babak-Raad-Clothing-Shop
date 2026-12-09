"""
The panel's "تک‌سایزها" screen: colours of products with only one (or two) sizes left, and the price form of each.
"""
import re

from django import forms
from django.db import transaction

from shop.currency import BASE_CURRENCY, CURRENCIES, fits_precision

from .availability import remaining_sizes, sizes_by_color
from .models import SingleSizeOffer, SingleSizeOfferPrice

SIZE_COUNTS = (1, 2)          # the two filters of the screen


def _row(variants, have, offer):
    product, color = variants[0].product, variants[0].color
    return {
        "product": product, "color": color, "color_id": color.pk if color else 0,
        "sizes": [{"size": v.size, "units": v.stock} for v in have], "total": len(variants),
        "units": sum(v.stock for v in have), "offer": offer,
        # saved for fewer sizes than are in stock now (restocked), or no longer cheaper than the product itself
        "paused": bool(offer) and (len(have) > offer.max_sizes or offer.price >= product.final_price),
    }


def rows():
    """{1: [row, ...], 2: [row, ...]}: colours of active products by the number of sizes still in stock."""
    offers = {(o.product_id, o.color_id): o for o in SingleSizeOffer.objects.all()}
    result = {n: [] for n in SIZE_COUNTS}
    for key, variants in sizes_by_color(product__is_active=True).items():
        have = remaining_sizes(variants, max(SIZE_COUNTS))
        if have:
            result[len(have)].append(_row(variants, have, offers.get(key)))
    for items in result.values():
        items.sort(key=lambda r: (r["product"].name, r["color"].name if r["color"] else ""))
    return result


def find_row(product_id, color_id):
    """The row of one product + colour (colour None = product without colours), or None when it does not qualify."""
    key = (product_id, color_id)
    variants = sizes_by_color(product_id=product_id, color_id=color_id, product__is_active=True).get(key)
    have = remaining_sizes(variants or [], max(SIZE_COUNTS))
    if not have:
        return None
    offer = SingleSizeOffer.objects.filter(product_id=product_id, color_id=color_id).prefetch_related("prices").first()
    return _row(variants, have, offer)


class MoneyField(forms.DecimalField):
    """Accepts "1,250,000" and Persian / Arabic digits and separators."""
    widget = forms.TextInput

    def to_python(self, value):
        if isinstance(value, str):
            value = value.replace("٬", ",").replace("،", ",").replace("٫", ".").strip()
            # commas only as thousands separators: "1,5" must be rejected, not read as 15
            if re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d+)?", value):
                value = value.replace(",", "")
        return super().to_python(value)


class SingleSizePriceForm(forms.Form):
    """One price in Toman, plus an optional one for every other currency the product is sold in."""

    def __init__(self, row, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.row = row
        product, offer = row["product"], row["offer"]
        foreign = [p.currency for p in product.currency_prices.all()]
        self.currencies = [BASE_CURRENCY, *foreign]
        self.current = {}
        for currency in self.currencies:
            self.current[currency] = product.price_in(currency)[1]
            saved = offer.price_in(currency) if offer else None
            self.fields[f"price_{currency}"] = MoneyField(
                required=currency == BASE_CURRENCY, max_digits=12, min_value=0,
                label=CURRENCIES[currency][0],
                initial=None if saved is None else f"{saved:.{CURRENCIES[currency][1]}f}",
                widget=forms.TextInput(attrs={"class": "p-input", "dir": "ltr", "inputmode": "decimal",
                                              "autocomplete": "off"}))

    def clean(self):
        data = super().clean()
        for currency in self.currencies:
            name = f"price_{currency}"
            price = data.get(name)
            if price is None:
                continue
            if price <= 0:
                self.add_error(name, "قیمت باید بیشتر از صفر باشد.")
            elif not fits_precision(price, currency):
                self.add_error(name, "تعداد رقم اعشار برای این ارز بیش از حد مجاز است.")
            elif price >= self.current[currency]:
                self.add_error(name, "قیمت تک‌سایز باید کمتر از قیمت فعلی محصول باشد.")
        return data

    @transaction.atomic
    def save(self):
        offer, _ = SingleSizeOffer.objects.update_or_create(
            product=self.row["product"], color=self.row["color"],
            defaults={"price": self.cleaned_data[f"price_{BASE_CURRENCY}"], "max_sizes": len(self.row["sizes"])})
        for currency in self.currencies[1:]:
            price = self.cleaned_data.get(f"price_{currency}")
            if price is None:
                SingleSizeOfferPrice.objects.filter(offer=offer, currency=currency).delete()
            else:
                SingleSizeOfferPrice.objects.update_or_create(
                    offer=offer, currency=currency, defaults={"price": price})
        return offer
