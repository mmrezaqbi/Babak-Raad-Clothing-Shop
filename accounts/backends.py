from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend


class EmailBackend(ModelBackend):
    """
    Authenticates by email only: authenticate(request, email=..., password=...).
    Usernames are never looked at here (the admin panel keeps using Django's ModelBackend).
    """

    def authenticate(self, request, email=None, password=None, **kwargs):
        if not email or password is None:
            return None
        User = get_user_model()
        # Email is not unique in the default User model; take the oldest account if duplicated.
        user = User._default_manager.filter(email__iexact=email.strip()).order_by("pk").first()
        if user is None:
            User().set_password(password)  # same timing as a real check (mitigates user enumeration)
            return None
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
