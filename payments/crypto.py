"""
Encryption of the gateway credentials stored in the database (Fernet: AES-128-CBC + HMAC-SHA256).

Keys come from PAYMENT_ENCRYPTION_KEYS (environment / secret manager, never the database). The first key encrypts;
all of them decrypt, so a key is rotated by putting the new one in front and running
`python manage.py rotate_payment_keys`.

A key derived from SECRET_KEY is always accepted for decryption (and is used for encryption while
PAYMENT_ENCRYPTION_KEYS is empty), so adding a dedicated key later never locks you out of the stored values.
"""
import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

PREFIX = "enc:v1:"


class Undecryptable(str):
    """
    A stored value that no configured key can read. It behaves like an empty string (the gateway counts as not
    configured) but keeps the ciphertext, so saving the row does not destroy it: restoring the key brings it back.
    """

    def __new__(cls, raw):
        obj = super().__new__(cls, "")
        obj.raw = raw
        return obj


def derive_key(secret):
    digest = hashlib.sha256(b"babak:payment-credentials:v1:" + secret.encode()).digest()
    return base64.urlsafe_b64encode(digest)


def _cipher():
    keys = []
    for key in settings.PAYMENT_ENCRYPTION_KEYS:
        try:
            keys.append(Fernet(key))
        except ValueError as exc:
            raise ImproperlyConfigured("PAYMENT_ENCRYPTION_KEYS: every key must be a Fernet key.") from exc
    for secret in (settings.SECRET_KEY, *getattr(settings, "SECRET_KEY_FALLBACKS", ())):
        keys.append(Fernet(derive_key(secret)))
    return MultiFernet(keys)


def encrypt(value):
    if isinstance(value, Undecryptable):
        return value.raw
    if not value:
        return ""
    return PREFIX + _cipher().encrypt(value.encode()).decode()


def decrypt(stored):
    """Plain text of a stored value. Values saved before encryption (no prefix) are returned unchanged."""
    if not stored or not stored.startswith(PREFIX):
        return stored or ""
    try:
        return _cipher().decrypt(stored[len(PREFIX):].encode()).decode()
    except (InvalidToken, UnicodeDecodeError):
        return Undecryptable(stored)
