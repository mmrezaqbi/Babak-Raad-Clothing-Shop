"""The "SEO analysis" button of the edit forms. Read-only: it never saves anything."""
from django.http import Http404
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_POST

from .models import SiteSettings
from .seo_analyzer import SPECS, analyze
from .views import get_res, need, panel_required


@panel_required
@require_POST
def seo_analysis(request, key, pk=None):
    res = get_res(key)
    if key not in SPECS:
        raise Http404
    need(request.user, res, "add" if pk is None else "change")
    obj = res.model() if pk is None else get_object_or_404(res.queryset(), pk=pk)
    data = request.POST.copy()
    # which inline table holds the picture gallery (inl0, inl1, ... follow the order in registry.py)
    data["seo_gallery"] = next((f"inl{i}" for i, inl in enumerate(res.inlines)
                                if inl.model.__name__ in ("ProductImage", "ArticleImage")), "")
    site_name = SiteSettings.load().site_name_fa or "Babak Raad"
    return render(request, "dashboard/_seo_report.html", {"report": analyze(key, obj, data, site_name)})
