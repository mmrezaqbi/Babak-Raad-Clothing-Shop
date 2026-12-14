from django.apps import AppConfig


class ShopConfig(AppConfig):
    name = 'shop'

    def ready(self):
        from django.db.models.signals import post_save

        from .facet_cache import connect_signals
        from .images import OPTIMIZED_MODELS, optimize_on_save

        connect_signals()

        for label in OPTIMIZED_MODELS:
            post_save.connect(optimize_on_save, sender=label, dispatch_uid=f"optimize-images-{label}")
