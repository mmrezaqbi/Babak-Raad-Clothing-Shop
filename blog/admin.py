from django.contrib import admin
from django.utils.html import format_html

from .models import Article, ArticleCategory, ArticleImage


@admin.register(ArticleCategory)
class ArticleCategoryAdmin(admin.ModelAdmin):
    list_display = ("__str__", "parent", "order", "is_active")
    list_editable = ("order", "is_active")
    list_filter = ("is_active", "parent")
    search_fields = ("name", "slug", "focus_keyword")
    prepopulated_fields = {"slug": ("name",)}
    fieldsets = (
        ("اطلاعات اصلی", {"fields": ("name", "parent", "description", "image", "order", "is_active")}),
        ("سئو", {"fields": ("slug", "seo_title", "meta_description", "focus_keyword")}),
    )


class ArticleImageInline(admin.TabularInline):
    model = ArticleImage
    extra = 1
    fields = ("image", "alt_text", "caption", "order", "insert_code",
              "image_en", "alt_text_en", "caption_en", "image_ar", "alt_text_ar", "caption_ar")
    readonly_fields = ("insert_code",)

    @admin.display(description="کد درج در متن")
    def insert_code(self, obj):
        if not obj.pk:
            return "ابتدا ذخیره کنید"
        return format_html("<code>{}</code>", obj.placeholder)


@admin.register(Article)
class ArticleAdmin(admin.ModelAdmin):
    list_display = ("title", "status", "published_at", "author", "noindex")
    list_filter = ("status", "categories", "noindex", "author")
    search_fields = ("title", "title_en", "title_ar", "slug", "focus_keyword")
    date_hierarchy = "published_at"
    prepopulated_fields = {"slug": ("title",)}
    filter_horizontal = ("categories",)
    autocomplete_fields = ("related_products",)
    inlines = [ArticleImageInline]
    fieldsets = (
        ("اطلاعات اصلی", {"fields": ("title", "status", "published_at", "author", "categories")}),
        ("محتوا", {"fields": ("excerpt", "content", "featured_image", "featured_image_alt", "related_products")}),
        ("ترجمه (انگلیسی / عربی)", {
            "fields": ("title_en", "title_ar", "excerpt_en", "excerpt_ar", "content_en", "content_ar",
                       "seo_title_en", "seo_title_ar", "meta_description_en", "meta_description_ar",
                       "featured_image_en", "featured_image_alt_en", "featured_image_ar", "featured_image_alt_ar"),
            "description": "خالی بگذارید تا متن و تصویر فارسی نمایش داده شود.",
        }),
        ("سئو", {
            "fields": (
                "slug", "seo_title", "meta_description",
                "focus_keyword", "focus_keyword_synonyms",
                "related_keywords", "related_keywords_synonyms",
                "canonical_url", "noindex",
            ),
        }),
    )

    def save_model(self, request, obj, form, change):
        if not obj.author_id:
            obj.author = request.user
        super().save_model(request, obj, form, change)