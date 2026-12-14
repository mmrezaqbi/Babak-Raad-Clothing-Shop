from django.apps import apps
from django.core.management.base import BaseCommand

from shop.images import OPTIMIZED_MODELS, avif_enabled, image_fields, make_derivatives


class Command(BaseCommand):
    help = ("Create the WebP / AVIF copies (400 - 1600 px) of the pictures that are already uploaded. "
            "Safe to run again: only missing copies are made. Run it once after an update that adds sizes or AVIF.")

    def handle(self, *args, **options):
        written = pictures = 0
        for label in OPTIMIZED_MODELS:
            model = apps.get_model(label)
            fields = image_fields(model)
            for instance in model.objects.all().iterator():
                for field in fields:
                    file = getattr(instance, field)
                    if not file:
                        continue
                    pictures += 1
                    written += make_derivatives(file)
        self.stdout.write(f"{pictures} pictures checked, {written} copies written"
                          f"{'' if avif_enabled() else ' (AVIF is off: IMAGE_AVIF=False or no AVIF support in Pillow)'}.")
