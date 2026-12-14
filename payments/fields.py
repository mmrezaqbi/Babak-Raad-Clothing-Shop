from django.db import models

from .crypto import decrypt, encrypt


class EncryptedCharField(models.CharField):
    """
    A CharField that is encrypted in the database and plain text in Python. `max_length` limits the plain text;
    the column is `text` because the ciphertext is longer. It cannot be searched or filtered by value.
    """

    def get_internal_type(self):
        return "TextField"

    def from_db_value(self, value, expression, connection):
        return decrypt(value)

    def get_prep_value(self, value):
        value = super().get_prep_value(value)
        return None if value is None else encrypt(value)
