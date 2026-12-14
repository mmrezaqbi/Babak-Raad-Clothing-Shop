from django.apps import AppConfig


class ShopConfig(AppConfig):
    name = 'shop'

    def ready(self):
        from django.db.models.signals import post_delete, post_save, pre_save

        from .facet_cache import connect_signals
        from .images import OPTIMIZED_MODELS, delete_copies_on_delete, optimize_on_save, prepare_on_save

        connect_signals()

        for label in OPTIMIZED_MODELS:
            # shrink a new upload before it is stored, make the WebP / AVIF copies after, remove them with the picture
            pre_save.connect(prepare_on_save, sender=label, dispatch_uid=f"prepare-images-{label}")
            post_save.connect(optimize_on_save, sender=label, dispatch_uid=f"optimize-images-{label}")
            post_delete.connect(delete_copies_on_delete, sender=label, dispatch_uid=f"delete-image-copies-{label}")
