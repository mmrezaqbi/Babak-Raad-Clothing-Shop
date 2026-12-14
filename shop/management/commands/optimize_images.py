from django.apps import apps
from django.core.management.base import BaseCommand

from shop.images import OPTIMIZED_MODELS, image_fields, make_derivatives


class Command(BaseCommand):
    help = "Create the small WebP copies of the pictures that are already uploaded (safe to run again)."

    def handle(self, *args, **options):
        written = 0
        for label in OPTIMIZED_MODELS:
            model = apps.get_model(label)
            fields = image_fields(model)
            for instance in model.objects.all().iterator():
                for field in fields:
                    written += make_derivatives(getattr(instance, field))
        self.stdout.write(f"{written} WebP files written.")
