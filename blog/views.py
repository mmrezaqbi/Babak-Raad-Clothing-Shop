from django.core.paginator import Paginator
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_GET

from dashboard.models import AboutPage, SitePage
from shop.currency import get_currency

from .homepage import build_home, catalog_cards
from .models import Article, ArticleCategory
from .search import KINDS, MIN_CHARS, SORTS, _page_links, normalize_query, results_context, suggest

ARTICLES_PER_PAGE = 9
RELATED_ARTICLES = 3


def homePage(request):
    return render(request, 'index.html', build_home(get_currency(request)))


def about_page(request):
    """templates/about.html: texts, features, stats and testimonials all come from the panel (AboutPage)."""
    about = AboutPage.load()
    return render(request, "about.html", {
        "about": about,
        "features": list(about.features.filter(is_active=True)) if about.show_features else [],
        "stats": list(about.stats.filter(is_active=True)) if about.show_stats else [],
        "testimonials": list(about.testimonials.filter(is_active=True)) if about.show_testimonials else [],
    })


def site_page(request, slug):
    """templates/page.html: a page created in the panel (محتوا › برگه‌های سایت). Unpublished pages are staff-only."""
    page = get_object_or_404(SitePage, slug=slug)
    user = request.user
    if not page.is_active and not (user.is_authenticated and user.is_staff):
        raise Http404
    return render(request, "page.html", {"page": page})


def article_list(request):
    """templates/articles.html: published articles, newest first, optionally of one category (?category=<slug>)."""
    published = Article.objects.published()
    categories = list(ArticleCategory.objects.filter(is_active=True))
    category = next((c for c in categories if c.slug == request.GET.get("category")), None)
    articles = category.all_articles() if category else published
    page = Paginator(articles.order_by("-published_at", "-pk"), ARTICLES_PER_PAGE).get_page(request.GET.get("page"))
    # only categories that lead somewhere (their own or a subcategory's published articles)
    chips = [c for c in categories if c.all_articles().exists()]
    return render(request, "articles.html", {
        "canonical_query": f"page={page.number}" if page.number > 1 else "",
        "page_obj": page, "pages": _page_links(page) if page.paginator.num_pages > 1 else [],
        "categories": chips, "category": category,
    })


def article_detail(request, slug):
    """templates/article.html. Drafts and scheduled articles are visible to staff only."""
    user = request.user
    qs = Article.objects.all() if (user.is_authenticated and user.is_staff) else Article.objects.published()
    article = get_object_or_404(qs.prefetch_related("images", "related_products", "categories"), slug=slug)
    similar = (Article.objects.published().filter(categories__in=article.categories.all())
               .exclude(pk=article.pk).distinct().order_by("-published_at", "-pk")[:RELATED_ARTICLES])
    related = catalog_cards([p.pk for p in article.related_products.all()], get_currency(request))
    return render(request, "article.html", {"article": article, "related_cards": related, "similar_articles": similar})


@require_GET
def search_suggest(request):
    """JSON for the live search box in the header."""
    query = normalize_query(request.GET.get("q"))
    if len(query) < MIN_CHARS:
        return JsonResponse({"query": query, "products": [], "articles": [], "all_url": ""})
    return JsonResponse(suggest(query, get_currency(request)))


@require_GET
def search_results(request):
    """templates/search-results.html"""
    query = normalize_query(request.GET.get("q"))
    kind = request.GET.get("type")
    sort = request.GET.get("sort")
    ctx = results_context(
        query,
        kind if kind in KINDS else "all",
        sort if sort in SORTS else "relevance",
        request.GET.get("page"),
        get_currency(request),
    )
    return render(request, "search-results.html", ctx)
