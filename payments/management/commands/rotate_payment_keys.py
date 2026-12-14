from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from payments.crypto import Undecryptable
from payments.models import PaymentGateway
from payments.providers import CREDENTIAL_FIELDS


class Command(BaseCommand):
    help = "Re-encrypt the gateway credentials with the first key of PAYMENT_ENCRYPTION_KEYS."

    @transaction.atomic
    def handle(self, *args, **options):
        gateways = list(PaymentGateway.objects.select_for_update())
        broken = [str(g.pk) for g in gateways
                  if any(isinstance(getattr(g, name), Undecryptable) for name in CREDENTIAL_FIELDS)]
        if broken:
            raise CommandError(f"Gateways {', '.join(broken)} cannot be decrypted; add the old key back first.")
        for gateway in gateways:
            gateway.save(update_fields=list(CREDENTIAL_FIELDS))
        self.stdout.write(self.style.SUCCESS(f"{len(gateways)} gateway(s) re-encrypted."))
