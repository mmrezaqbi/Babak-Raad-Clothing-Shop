"""`python manage.py check --deploy` catches unsafe payment settings before (or right after) a deployment."""
from django.conf import settings
from django.core import checks
from django.db import DatabaseError

from .providers import CREDENTIAL_FIELDS


@checks.register(checks.Tags.security, deploy=True)
def payment_security(app_configs, **kwargs):
    from .crypto import Undecryptable
    from .models import PaymentGateway

    problems = []
    if settings.PAYMENT_SANDBOX_ALLOWED and not settings.DEBUG:
        problems.append(checks.Warning(
            "PAYMENT_SANDBOX_ALLOWED is on while DEBUG is off: test payments can mark real orders as paid.",
            id="payments.W001"))
    if not settings.PAYMENT_ENCRYPTION_KEYS:
        problems.append(checks.Warning(
            "PAYMENT_ENCRYPTION_KEYS is empty: gateway credentials are encrypted with a key derived from SECRET_KEY.",
            id="payments.W002"))
    try:
        for gateway in PaymentGateway.objects.all():
            if gateway.is_active and gateway.sandbox and not settings.DEBUG:
                problems.append(checks.Error(
                    f"Payment gateway {gateway.pk} is active in sandbox mode.", id="payments.E001"))
            if any(isinstance(getattr(gateway, name), Undecryptable) for name in CREDENTIAL_FIELDS):
                problems.append(checks.Error(
                    f"Credentials of payment gateway {gateway.pk} cannot be decrypted with the configured keys.",
                    id="payments.E002"))
    except DatabaseError:       # before the first migrate
        pass
    return problems
