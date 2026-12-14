"""Secret credentials are never sent back to the browser: an empty box keeps the stored value."""
from django import forms

from .crypto import Undecryptable
from .providers import CREDENTIAL_FIELDS, SECRET_FIELDS

CLEAR = "-"


class KeepSecretField(forms.CharField):
    def __init__(self, current, **kwargs):
        self.current = "" if current is None else current
        note = "ذخیره شده است؛ خالی بگذارید تا تغییر نکند، یا - بنویسید تا پاک شود." if self.current else ""
        if isinstance(self.current, Undecryptable):
            note = "مقدار ذخیره‌شده با کلید فعلی سرور خوانده نمی‌شود؛ دوباره وارد کنید یا کلید قبلی را برگردانید."
        kwargs.setdefault("widget", forms.PasswordInput(attrs={
            "class": "p-input", "dir": "ltr", "autocomplete": "new-password"}))
        super().__init__(required=False, help_text=note, **kwargs)

    def clean(self, value):
        value = super().clean(value)
        if value == CLEAR:
            return ""
        return value or self.current

    def has_changed(self, initial, data):
        return not self.disabled and bool(data)     # an empty box keeps the stored value


def protect_secrets(form):
    for name in CREDENTIAL_FIELDS:
        old = form.fields.get(name)
        unreadable = isinstance(getattr(form.instance, name, ""), Undecryptable)
        if old is not None and (name in SECRET_FIELDS or unreadable):
            form.fields[name] = KeepSecretField(getattr(form.instance, name), label=old.label,
                                                max_length=old.max_length)


class GatewayAdminForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        protect_secrets(self)
