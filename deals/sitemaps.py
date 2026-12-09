from django.urls import reverse

from config.sitemaps import SiteSitemap

from .models import DealsPageSettings


class DealsSitemap(SiteSitemap):
    """The deals page in every language. Left out when it is unpublished, noindex, or switched off for the sitemap."""
    i18n = True
    alternates = True
    x_default = True

    def items(self):
        cfg = DealsPageSettings.cached()
        return ["deals:list"] if (cfg.is_enabled and cfg.in_sitemap and not cfg.noindex) else []

    def location(self, item):
        return reverse(item)

    def priority(self, item):
        return float(DealsPageSettings.cached().sitemap_priority)

    def changefreq(self, item):
        return DealsPageSettings.cached().sitemap_changefreq

    def lastmod(self, item):
        return DealsPageSettings.cached().updated_at
