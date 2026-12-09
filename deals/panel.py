"""Panel screens of the deals page. dashboard/registry.py calls ``resources`` and adds the result to the menu."""
from .models import DealsPageSettings


def resources(Resource, T3):
    return [
        Resource(
            "deals-page", DealsPageSettings, "صفحهٔ تخفیف‌ها", "bi-lightning-charge", columns=(), singleton=True,
            can_add=False, can_delete=False,
            fieldsets=(
                ("انتشار", ("is_enabled",)),
                ("بالای صفحه", T3("badge") + T3("title") + T3("subtitle") + ("hero_image", "show_countdown", "enable_3d")),
                ("بخش محصولات تخفیف‌خورده",
                 ("show_discounts",) + T3("discounts_title") + T3("discounts_subtitle")
                 + ("default_sort", "per_page", "show_category_filter", "low_stock_max_sizes")),
                ("سئو (موتورهای جستجو و شبکه‌های اجتماعی)",
                 T3("seo_title") + T3("meta_description") + T3("meta_keywords")
                 + ("focus_keyword", "og_image", "canonical_url", "noindex", "structured_data")),
                ("نقشهٔ سایت (sitemap.xml)", ("in_sitemap", "sitemap_priority", "sitemap_changefreq")),
            )),
    ]
