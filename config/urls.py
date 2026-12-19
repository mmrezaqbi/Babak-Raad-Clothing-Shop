from urllib.parse import urlsplit

from django.conf import settings
from django.conf.urls.i18n import i18n_patterns
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.sitemaps.views import sitemap
from django.http import HttpResponse
from django.urls import include, path
from django.utils import translation
from django.views.i18n import set_language

from shop.views import set_currency

from deals.sitemaps import DealsSitemap
from .sitemaps import ArticleSitemap, CategorySitemap, ProductSitemap, SitePageSitemap, StaticViewSitemap


SITEMAPS = {'static': StaticViewSitemap, 'pages': SitePageSitemap, 'categories': CategorySitemap,
            'products': ProductSitemap, 'articles': ArticleSitemap, 'deals': DealsSitemap}


def robots_txt(request):
    """
    Private areas stay out of search results; every public page, image and static file stays open.
    The language prefix (/fa/, /en/, /ar/) is matched with the * wildcard, which Google and Bing both support.
    """
    lines = [
        "User-agent: *",
        "Disallow: /admin/",
        "Disallow: /panel/",
        "Disallow: /payments/",
        "Disallow: /currency/",
        "Disallow: /i18n/",
        "Disallow: /*/cart/",
        "Disallow: /*/orders/",
        "Disallow: /*/accounts/",
        "Disallow: /*/wishlist/",
        "Disallow: /*/compare/",
        "Disallow: /*/search/",
        "Disallow: /*/tryon/",
        "",
        f"Sitemap: {settings.SITE_URL.rstrip('/')}/sitemap.xml",
    ]
    response = HttpResponse("\n".join(lines) + "\n", content_type="text/plain; charset=utf-8")
    response["Cache-Control"] = "public, max-age=3600"
    return response


def switch_language(request):
    """
    set_language ی جنگو فقط وقتی آدرس را ترجمه می‌کند که زبان فعال با پیشوند آدرس یکی باشد
    (تیکت‌های #28567 و #37086). پس اول زبانِ خودِ آدرس next را فعال می‌کنیم.
    """
    next_path = urlsplit(request.POST.get("next", "")).path
    source = translation.get_language_from_path(next_path) or settings.LANGUAGE_CODE
    with translation.override(source):
        return set_language(request)


urlpatterns = [
    path('admin/', admin.site.urls),
    path('i18n/setlang/', switch_language, name='set_language'),
    path('currency/', set_currency, name='set_currency'),
    path('robots.txt', robots_txt),
    path('sitemap.xml', sitemap,
         {'sitemaps': SITEMAPS},
         name='django.contrib.sitemaps.views.sitemap'),
    path('panel/', include('dashboard.urls')),
    # warehouse API: outside i18n_patterns, authenticated by an HMAC signature
    path('api/fibonacci/v1/', include('fibonacci_api.urls')),
    # bank return addresses: outside i18n_patterns so they never depend on the visitor's language
    path('payments/', include('payments.urls')),
]

urlpatterns += i18n_patterns(
    path('', include('blog.urls')),
    path('', include('deals.urls')),
    path('', include('shop.urls')),
    path('cart/', include('cart.urls')),
    path('', include('wishlist.urls')),
    path('orders/', include('orders.urls')),
    path('accounts/', include('accounts.urls')),
    path('tryon/', include('tryon.urls')),
    prefix_default_language=True,
)

urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)