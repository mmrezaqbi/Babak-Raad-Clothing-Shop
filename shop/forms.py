from django import forms
from django.utils.translation import gettext_lazy as _


class ReviewForm(forms.Form):
    """Review + star rating from the product page. `website` is a honeypot: humans never fill it in."""
    rating = forms.IntegerField(
        min_value=1, max_value=5,
        error_messages={"required": _("Please choose a star rating."),
                        "min_value": _("Please choose a star rating."),
                        "max_value": _("Please choose a star rating."),
                        "invalid": _("Please choose a star rating.")},
    )
    title = forms.CharField(max_length=100, required=False)
    body = forms.CharField(
        min_length=5, max_length=2000, strip=True, widget=forms.Textarea,
        error_messages={"required": _("Please write your review."),
                        "min_length": _("Your review is too short."),
                        "max_length": _("Your review is too long.")},
    )
    name = forms.CharField(max_length=60, required=False)
    email = forms.EmailField(required=False)
    website = forms.CharField(required=False)

    def __init__(self, *args, guest=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.guest = guest

    def clean_name(self):
        name = self.cleaned_data.get("name", "").strip()
        if self.guest and not name:
            raise forms.ValidationError(_("Please enter your name."))
        return name
