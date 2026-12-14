"""The addresses the site asks Google to index: exactly the ones of sitemap.xml."""
from types import SimpleNamespace
from urllib.parse import urldefrag, urlsplit

from django.conf import settings
from django.utils.encoding import uri_to_iri


def key(url):
    """One spelling per address, so Google's %-encoded Persian slugs match ours."""
    return uri_to_iri(urldefrag(url or "")[0])


def sitemap_urls():
    from config.urls import SITEMAPS

    site = SimpleNamespace(domain=urlsplit(settings.SITE_URL).netloc)
    urls = []
    for sitemap_class in SITEMAPS.values():
        sitemap = sitemap_class()
        for number in sitemap.paginator.page_range:
            urls += [item["location"] for item in sitemap.get_urls(page=number, site=site)]
    return list(dict.fromkeys(urls))
