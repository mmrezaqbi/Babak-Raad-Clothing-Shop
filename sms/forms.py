import re

from django import forms

from payments.forms import KeepSecretField

from .phone import normalize_mobile
from .services import MAX_MANUAL_RECIPIENTS


def protect_password(form):
    """The stored password is never sent back to the browser; an empty box keeps it."""
    old = form.fields.get("password")
    if old is not None:
        form.fields["password"] = KeepSecretField(form.instance.password, label=old.label, max_length=old.max_length)


class SendForm(forms.Form):
    recipients = forms.CharField(label="گیرندگان", widget=forms.Textarea(attrs={"class": "p-input", "rows": 4, "dir": "ltr"}),
                                 help_text="هر شماره در یک خط (یا با ویرگول جدا کنید). فقط موبایل ایرانی.")
    text = forms.CharField(label="متن پیامک", max_length=500,
                           widget=forms.Textarea(attrs={"class": "p-input", "rows": 4, "dir": "auto"}))

    def clean_recipients(self):
        numbers, bad = [], []
        for raw in (x.strip() for x in re.split(r"[\n\r,;،]+", self.cleaned_data["recipients"])):
            if not raw:
                continue
            mobile = normalize_mobile(raw)
            if not mobile:
                bad.append(raw)
            elif mobile not in numbers:
                numbers.append(mobile)
        if bad:
            raise forms.ValidationError("شمارهٔ نامعتبر: " + "، ".join(bad[:5]))
        if not numbers:
            raise forms.ValidationError("حداقل یک شماره وارد کنید.")
        if len(numbers) > MAX_MANUAL_RECIPIENTS:
            raise forms.ValidationError(f"در هر بار حداکثر {MAX_MANUAL_RECIPIENTS} شماره.")
        return numbers
