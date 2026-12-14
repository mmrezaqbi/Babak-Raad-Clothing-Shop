"""
Short-lived cache of the shop sidebar numbers (live counts and price slider ends), which change rarely but cost
several grouped queries on a large catalogue.

Saving or deleting a product, price, stock row or category empties it (a new "version"). Changes that bypass
signals (queryset.update, a sale window opening or closing) show after at most SHOP_CACHE_SECONDS.
With the default in-memory cache every worker process has its own copy; set REDIS_URL to share one.
"""
import hashlib
import uuid

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.db.models.signals import m2m_changed, post_delete, post_save

VERSION_KEY = "shop:facets:version"


def _version():
    return cache.get_or_set(VERSION_KEY, lambda: uuid.uuid4().hex, None)


def cached(parts, build):
    """`build()`, remembered under `parts` for settings.SHOP_CACHE_SECONDS (0 = no caching)."""
    seconds = settings.SHOP_CACHE_SECONDS
    if not seconds:
        return build()
    digest = hashlib.sha1(repr(parts).encode()).hexdigest()
    return cache.get_or_set(f"shop:facets:{_version()}:{digest}", build, seconds)


def _new_version():
    cache.set(VERSION_KEY, uuid.uuid4().hex, None)


def invalidate(**kwargs):
    _new_version()
    transaction.on_commit(_new_version)     # again, in case another request cached the old rows meanwhile


def connect_signals():
    from .models import Category, Product, ProductPrice, ProductVariant

    for model in (Category, Product, ProductPrice, ProductVariant):
        post_save.connect(invalidate, sender=model, dispatch_uid=f"facets-save-{model.__name__}")
        post_delete.connect(invalidate, sender=model, dispatch_uid=f"facets-delete-{model.__name__}")
    for field in ("categories", "sizes", "colors"):
        m2m_changed.connect(invalidate, sender=getattr(Product, field).through, dispatch_uid=f"facets-m2m-{field}")
