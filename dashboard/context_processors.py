from django.core.cache import cache
from django.db.models import Prefetch
from django.utils.translation import get_language

from .models import Announcement, FooterColumn, MenuItem, SiteSettings, SocialLink


def site(request):
    """site, header_menu, footer_columns, legal_links, social_links, announcements for every public page."""
    lang = (get_language() or "fa")[:2]
    key = f"dash_ctx:{lang}"
    data = cache.get(key)
    if data is None:
        active = MenuItem.objects.filter(is_active=True)
        data = {
            "site": SiteSettings.cached(),
            "header_menu": list(active.filter(place=MenuItem.Place.HEADER, parent__isnull=True)
                                .select_related("mega_menu")
                                .prefetch_related(Prefetch("children", queryset=active))),
            "footer_columns": list(FooterColumn.objects.filter(is_active=True)
                                   .prefetch_related(Prefetch("items", queryset=active))),
            "legal_links": list(active.filter(place=MenuItem.Place.LEGAL)),
            "social_links": list(SocialLink.objects.filter(is_active=True)),
            "announcements": list(Announcement.objects.filter(is_active=True)),
        }
        cache.set(key, data, 300)
    return data
