from django import forms
from django.contrib.auth import authenticate, get_user_model, password_validation
from django.utils.translation import gettext_lazy as _

from .throttle import seconds_locked, wait_message_minutes

User = get_user_model()


class LoginForm(forms.Form):
    email = forms.EmailField(label=_("Email"), max_length=254,
                             error_messages={"invalid": _("Enter a valid email address.")})
    password = forms.CharField(label=_("Password"), strip=False, widget=forms.PasswordInput)
    remember = forms.BooleanField(label=_("Remember me"), required=False)

    error_messages = {
        "invalid_login": _("Incorrect email or password."),
        "inactive": _("This account is inactive."),
        "locked": _("Too many failed attempts. Please try again in %(minutes)s minutes."),
    }

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        self.user_cache = None
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned = super().clean()
        email, password = cleaned.get("email"), cleaned.get("password")
        if email and password:
            # Checked first: while locked, nothing may reveal whether the password was right.
            wait = seconds_locked(self.request, email) if self.request is not None else 0
            if wait:
                raise forms.ValidationError(self.error_messages["locked"], code="locked",
                                            params={"minutes": wait_message_minutes(wait)})
            self.user_cache = authenticate(self.request, email=email, password=password)
            if self.user_cache is None:
                inactive = User._default_manager.filter(email__iexact=email.strip(), is_active=False).first()
                if inactive is not None and inactive.check_password(password):
                    raise forms.ValidationError(self.error_messages["inactive"], code="inactive")
                raise forms.ValidationError(self.error_messages["invalid_login"], code="invalid_login")
        return cleaned

    def get_user(self):
        return self.user_cache


class RegisterForm(forms.Form):
    full_name = forms.CharField(label=_("Full Name"), max_length=150)
    email = forms.EmailField(label=_("Email"), max_length=254)
    password = forms.CharField(label=_("Password"), strip=False, widget=forms.PasswordInput)
    confirm_password = forms.CharField(label=_("Confirm Password"), strip=False, widget=forms.PasswordInput)
    terms = forms.BooleanField(
        label=_("Terms"), error_messages={"required": _("You must accept the terms to create an account.")},
    )

    def clean_full_name(self):
        name = " ".join(self.cleaned_data["full_name"].split())
        if not name:
            raise forms.ValidationError(_("Please enter your name."))
        return name

    def clean_email(self):
        email = User._default_manager.normalize_email(self.cleaned_data["email"]).lower()
        if User._default_manager.filter(email__iexact=email).exists() or \
                User._default_manager.filter(**{f"{User.USERNAME_FIELD}__iexact": email}).exists():
            raise forms.ValidationError(_("An account with this email already exists. Please sign in."))
        return email

    def clean(self):
        cleaned = super().clean()
        password, confirm = cleaned.get("password"), cleaned.get("confirm_password")
        if password and confirm and password != confirm:
            self.add_error("confirm_password", _("The password and its confirmation do not match."))
        elif password:
            first, _sep, last = cleaned.get("full_name", "").partition(" ")
            probe = User(username=cleaned.get("email", ""), email=cleaned.get("email", ""),
                         first_name=first, last_name=last)
            try:
                password_validation.validate_password(password, probe)
            except forms.ValidationError as exc:
                self.add_error("password", exc)
        return cleaned

    def save(self):
        first, _sep, last = self.cleaned_data["full_name"].partition(" ")
        email = self.cleaned_data["email"]
        return User.objects.create_user(
            username=email,  # email doubles as the username (max 150 chars, unique)
            email=email,
            password=self.cleaned_data["password"],
            first_name=first[:150],
            last_name=last[:150],
        )
