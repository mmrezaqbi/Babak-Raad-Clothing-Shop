"""Forms of the customer account page (templates/account.html)."""
from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import PasswordChangeForm
from django.core.validators import RegexValidator
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from shop.forms import ReviewForm

from .models import Address, Profile

User = get_user_model()

# Countries the shop ships to (Order.country / Address.country store the 2-letter code).
COUNTRY_CHOICES = [
    ("IR", _("Iran")),
    ("OM", _("Oman")),
    ("IQ", _("Iraq")),
    ("KW", _("Kuwait")),
    ("BH", _("Bahrain")),
    ("JO", _("Jordan")),
    ("AE", _("United Arab Emirates")),
    ("QA", _("Qatar")),
    ("SA", _("Saudi Arabia")),
]
COUNTRY_NAMES = dict(COUNTRY_CHOICES)


def style_fields(form):
    """Give every widget its Bootstrap class (the template prints the widgets as they are)."""
    for field in form.fields.values():
        widget = field.widget
        if isinstance(widget, forms.CheckboxInput):
            css = "form-check-input"
        elif isinstance(widget, forms.Select):
            css = "form-select"
        else:
            css = "form-control"
        widget.attrs.setdefault("class", css)


def phone_validator():
    # Same pattern as Order.phone / Address.phone, with a translated message.
    return RegexValidator(r"^\+?[0-9\s\-]{7,20}$", _("Enter a valid phone number."))


class ProfileForm(forms.Form):
    """Name, e-mail and phone. The site uses the e-mail as the username (see RegisterForm)."""

    first_name = forms.CharField(label=_("First name"), max_length=150)
    last_name = forms.CharField(label=_("Last name"), max_length=150, required=False)
    email = forms.EmailField(label=_("Email"), max_length=150)
    phone = forms.CharField(label=_("Phone number"), max_length=20, required=False)
    current_password = forms.CharField(
        label=_("Current Password"), required=False, strip=False,
        widget=forms.PasswordInput(render_value=False),
    )

    def __init__(self, user, *args, **kwargs):
        self.user = user
        kwargs.setdefault("initial", {
            "first_name": user.first_name,
            "last_name": user.last_name,
            "email": user.email,
            "phone": Profile.for_user(user).phone,
        })
        super().__init__(*args, **kwargs)
        self.fields["phone"].validators.append(phone_validator())
        style_fields(self)

    def clean_email(self):
        email = User._default_manager.normalize_email(self.cleaned_data["email"]).lower()
        taken = User._default_manager.exclude(pk=self.user.pk).filter(
            Q(email__iexact=email) | Q(**{f"{User.USERNAME_FIELD}__iexact": email})
        )
        if taken.exists():
            raise forms.ValidationError(_("This email address is already used by another account."))
        return email

    def clean(self):
        cleaned = super().clean()
        email = cleaned.get("email")
        if email and email.casefold() != (self.user.email or "").casefold():
            password = cleaned.get("current_password")
            if not password or not self.user.check_password(password):
                self.add_error("current_password", _("Enter your current password to change your email."))
        return cleaned

    def save(self):
        user = self.user
        old_email = user.email or ""
        new_email = self.cleaned_data["email"]
        user.first_name = self.cleaned_data["first_name"].strip()
        user.last_name = self.cleaned_data["last_name"].strip()
        # Customers sign in with their e-mail, which is also their username: keep both in step.
        # Staff keep their own username because the admin panel signs in with it.
        if not user.is_staff and user.get_username().lower() == old_email.lower():
            setattr(user, User.USERNAME_FIELD, new_email)
        user.email = new_email
        user.save()
        profile = Profile.for_user(user)
        profile.phone = self.cleaned_data["phone"].strip()
        profile.save(update_fields=["phone", "updated_at"])
        return user


class EmailPreferencesForm(forms.ModelForm):
    class Meta:
        model = Profile
        fields = ["email_order_updates", "email_promotions", "email_newsletter"]
        labels = {
            "email_order_updates": _("Order Updates"),
            "email_promotions": _("Promotions"),
            "email_newsletter": _("Newsletter"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        style_fields(self)
        for field in self.fields.values():
            field.widget.attrs.update({"role": "switch", "aria-label": str(field.label)})


class AccountPasswordChangeForm(PasswordChangeForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["old_password"].label = _("Current Password")
        self.fields["new_password1"].label = _("New Password")
        self.fields["new_password2"].label = _("Confirm Password")
        # The form lives in a tab that may be hidden: it must not grab the focus when the page loads.
        self.fields["old_password"].widget.attrs.pop("autofocus", None)
        style_fields(self)


class DeleteAccountForm(forms.Form):
    password = forms.CharField(
        label=_("Current Password"), strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )
    confirm = forms.BooleanField(
        label=_("Yes, permanently delete my account"),
        error_messages={"required": _("Please confirm that you want to delete your account.")},
    )

    def __init__(self, user, *args, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        style_fields(self)

    def clean_password(self):
        password = self.cleaned_data["password"]
        if not self.user.check_password(password):
            raise forms.ValidationError(_("The password is incorrect."))
        return password


class AddressForm(forms.ModelForm):
    country = forms.ChoiceField(label=_("Country"), choices=COUNTRY_CHOICES, initial="IR")

    class Meta:
        model = Address
        fields = [
            "label", "full_name", "phone", "country", "province", "city",
            "address", "address_line2", "postal_code", "is_default",
        ]
        labels = {
            "label": _("Address name"),
            "full_name": _("Recipient name"),
            "phone": _("Phone number"),
            "province": _("Province / State"),
            "city": _("City"),
            "address": _("Address"),
            "address_line2": _("Apartment / Unit"),
            "postal_code": _("Postal code"),
            "is_default": _("Use as my default address"),
        }
        help_texts = {"label": ""}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        phone = self.fields["phone"]
        phone.validators = [v for v in phone.validators if not isinstance(v, RegexValidator)] + [phone_validator()]
        # An address saved with a country outside the list (e.g. entered in the admin) stays editable.
        current = self.instance.country if self.instance.pk else None
        if current and current not in COUNTRY_NAMES:
            self.fields["country"].choices = [*COUNTRY_CHOICES, (current, current)]
        style_fields(self)


class AccountReviewForm(ReviewForm):
    """The rating / title / text of a review the customer is editing (name and e-mail are already known)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("name", "email", "website"):
            del self.fields[name]
