import io

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from PIL import Image

from shop.models import Category


def png():
    buffer = io.BytesIO()
    Image.new("RGB", (2, 2)).save(buffer, "PNG")
    return buffer.getvalue()


class UploadValidationTests(TestCase):
    def check(self, name, data):
        Category(name="x", slug="x", image=SimpleUploadedFile(name, data)).full_clean()

    def test_real_picture_is_accepted(self):
        self.check("a.png", png())

    def test_disguised_files_are_rejected(self):
        for name, data in (("a.png", b"<script>alert(1)</script>"), ("a.jpg", png()), ("a.php", png())):
            with self.assertRaises(ValidationError, msg=name):
                self.check(name, data)
