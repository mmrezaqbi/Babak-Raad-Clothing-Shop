"""When the slug of a public page changes in the panel (or admin), a 301 from the old address is made."""
from urllib.parse import quote

from django.db.models.signals import post_save, pre_save
from django.urls import reverse
from django.utils import translation

from blog.models import Article, ArticleCategory
from dashboard.models import SitePage
from shop.models import Category, Product

from .models import Redirect
from .paths import LANGS, normalize, split_lang


def _page(route):
    def build(slug):
        with translation.override("fa"):
            return split_lang(normalize(reverse(route, args=[slug])))[1]
    return build


def _listing(base):
    return lambda slug: normalize(f"{base}?category={quote(slug)}")


def _live(obj):
    if isinstance(obj, Article):
        return obj.status == Article.Status.PUBLISHED
    return getattr(obj, "is_active", True)


ADDRESSES = {
    Product: _page("shop:product"),
    Article: _page("article_detail"),
    SitePage: _page("site_page"),
    Category: _listing("/shop/"),
    ArticleCategory: _listing("/articles/"),
}


def remember(sender, instance, raw=False, **kwargs):
    instance._old_page = None
    if instance.pk and not raw:
        old = sender.objects.filter(pk=instance.pk).first()
        if old and old.slug and _live(old):
            instance._old_page = old.slug


def redirect_moved(sender, instance, raw=False, **kwargs):
    if raw or not instance.slug:
        return
    build = ADDRESSES[sender]
    new = build(instance.slug)
    old_slug = getattr(instance, "_old_page", None)
    if not old_slug or old_slug != instance.slug:
        # this address is a real page now: an automatic rule that leads away from it is obsolete
        Redirect.objects.filter(automatic=True, old_path__in=[new] + [f"/{c}{new}" for c in LANGS]).delete()
    if old_slug and old_slug != instance.slug:
        old = build(old_slug)
        rule = Redirect.objects.filter(old_path=old).first() or Redirect(old_path=old)
        rule.new_path, rule.status_code, rule.is_active, rule.automatic = new, 301, True, True
        rule.save()


for model in ADDRESSES:
    pre_save.connect(remember, sender=model, dispatch_uid=f"redirects-pre-{model._meta.label}")
    post_save.connect(redirect_moved, sender=model, dispatch_uid=f"redirects-post-{model._meta.label}")
