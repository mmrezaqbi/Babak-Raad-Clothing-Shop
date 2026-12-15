from urllib.parse import quote, urlsplit

from django.conf import settings
from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from blog.models import Article
from dashboard.models import AboutPage, SitePage
from shop.currency import LANGUAGE_CURRENCIES
from shop.models import Product


class SiteSitemap(Sitemap):
    """
    Base of every sitemap: the scheme of the addresses comes from SITE_URL (not from the request), so a site
    behind an HTTPS proxy never lists http:// addresses.
    """

    @property
    def protocol(self):
        return urlsplit(settings.SITE_URL).scheme or None


class StaticViewSitemap(SiteSitemap):
    i18n = True          # برای هر زبان یک URL
    alternates = True    # <xhtml:link hreflang> برای هر URL
    x_default = True     # x-default روی زبان پیش‌فرض
    changefreq = 'weekly'
    priority = 0.8

    def items(self):
        items = ['home', 'shop:list', 'article_list']
        if not AboutPage.load().noindex:
            items.append('about')
        return items

    def location(self, item):
        return reverse(item)


class SitePageSitemap(SiteSitemap):
    """Pages created in the panel; unpublished and noindex pages are left out."""
    i18n = True
    alternates = True
    x_default = True
    changefreq = 'monthly'
    priority = 0.5

    def items(self):
        # a page whose canonical points elsewhere is not listed: the sitemap must only hold canonical addresses
        return SitePage.objects.filter(is_active=True, noindex=False, canonical_url='').order_by('order', 'pk')

    def lastmod(self, obj):
        return obj.updated_at


class ProductSitemap(SiteSitemap):
    i18n = True
    alternates = True
    x_default = True
    changefreq = 'weekly'
    priority = 0.9

    def items(self):
        return Product.objects.filter(is_active=True).prefetch_related('currency_prices').order_by('pk')

    def get_languages_for_item(self, item):
        """Only advertise language URLs with real copy and a price in that language's default currency."""
        languages = []
        for language, currencies in LANGUAGE_CURRENCIES.items():
            if language == 'fa':
                has_translation = True
            else:
                has_translation = bool(
                    getattr(item, f'name_{language}', '').strip()
                    and getattr(item, f'description_{language}', '').strip()
                )
            if has_translation and currencies and item.price_in(currencies[0]) is not None:
                languages.append(language)
        return languages

    def lastmod(self, obj):
        return obj.updated_at


class ArticleSitemap(SiteSitemap):
    """Published blog articles; noindex articles and articles with a custom canonical address are left out."""
    i18n = True
    alternates = True
    x_default = True
    changefreq = 'monthly'
    priority = 0.6

    def items(self):
        return Article.objects.published().filter(noindex=False, canonical_url='').order_by('-published_at', 'pk')

    def lastmod(self, obj):
        return obj.updated_at


class CategorySitemap(SiteSitemap):
    """
    Product categories that have at least one active product (a parent counts through its subcategories).
    Their address is the shop page filtered by that one category: /<lang>/shop/?category=<slug>
    """
    i18n = True
    alternates = True
    x_default = True
    changefreq = 'weekly'
    priority = 0.7

    def items(self):
        from shop.filters import _category_tree      # imported here: it pulls in the whole catalogue code
        flat, _covers = _category_tree()
        return [category for category, _depth in flat]

    def location(self, item):
        return f"{reverse('shop:list')}?category={quote(item.slug)}"

    def lastmod(self, obj):
        return obj.updated_at
