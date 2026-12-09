"""Secret credentials are never sent back to the browser: an empty box keeps the stored value."""
from django import forms

from .providers import SECRET_FIELDS

CLEAR = "-"


class KeepSecretField(forms.CharField):
    def __init__(self, current, **kwargs):
        self.current = current or ""
        note = "ذخیره شده است؛ خالی بگذارید تا تغییر نکند، یا - بنویسید تا پاک شود." if self.current else ""
        kwargs.setdefault("widget", forms.PasswordInput(attrs={
            "class": "p-input", "dir": "ltr", "autocomplete": "new-password"}))
        super().__init__(required=False, help_text=note, **kwargs)

    def clean(self, value):
        value = super().clean(value)
        if value == CLEAR:
            return ""
        return value or self.current


def protect_secrets(form):
    for name in SECRET_FIELDS:
        old = form.fields.get(name)
        if old is not None:
            form.fields[name] = KeepSecretField(getattr(form.instance, name), label=old.label,
                                                max_length=old.max_length)


class GatewayAdminForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        protect_secrets(self)
