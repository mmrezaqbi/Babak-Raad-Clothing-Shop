from django.core.exceptions import ValidationError
from django.db import connection
from django.test import TestCase, override_settings

from .crypto import PREFIX
from .models import PaymentGateway


class CredentialEncryptionTests(TestCase):
    def raw(self, pk):
        with connection.cursor() as cursor:
            cursor.execute("SELECT password FROM payments_paymentgateway WHERE id = %s", [pk])
            return cursor.fetchone()[0]

    def test_stored_encrypted_and_read_back(self):
        gateway = PaymentGateway.objects.create(provider="mellat", password="top-secret")
        self.assertTrue(self.raw(gateway.pk).startswith(PREFIX))
        self.assertNotIn("top-secret", self.raw(gateway.pk))
        self.assertEqual(PaymentGateway.objects.get(pk=gateway.pk).password, "top-secret")

    def test_wrong_key_does_not_destroy_the_value(self):
        gateway = PaymentGateway.objects.create(provider="mellat", password="top-secret")
        stored = self.raw(gateway.pk)
        with override_settings(SECRET_KEY="another-key", SECRET_KEY_FALLBACKS=[], PAYMENT_ENCRYPTION_KEYS=[]):
            broken = PaymentGateway.objects.get(pk=gateway.pk)
            self.assertEqual(broken.password, "")
            broken.save()
        self.assertEqual(self.raw(gateway.pk), stored)


class SandboxProtectionTests(TestCase):
    def gateway(self):
        return PaymentGateway(provider="zarinpal", sandbox=True, is_active=True)

    @override_settings(PAYMENT_SANDBOX_ALLOWED=False)
    def test_refused_on_a_live_site(self):
        self.assertFalse(self.gateway().is_configured)
        with self.assertRaises(ValidationError):
            self.gateway().clean()

    @override_settings(PAYMENT_SANDBOX_ALLOWED=True)
    def test_allowed_on_a_test_server(self):
        self.assertTrue(self.gateway().is_configured)
        self.gateway().clean()
