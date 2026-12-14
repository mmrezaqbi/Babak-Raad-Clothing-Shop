import re

from django import forms
from django.contrib import admin, messages
from django.forms.models import BaseInlineFormSet

from .currency import FOREIGN_CURRENCY_CHOICES
from .models import auto_variants
from .models import Category, Color, Product, ProductImage, ProductPrice, ProductVariant, Review, Size, SizeChartRow, Garment


class ProductPriceInline(admin.TabularInline):
    model = ProductPrice
    extra = 0
    max_num = len(FOREIGN_CURRENCY_CHOICES)


FILENAME_ALT = re.compile(r"^\s*(img|dsc|image|photo|screenshot|whatsapp)?[\s_\-]*\d*[\w\-. ]*\.(jpe?g|png|webp|avif|gif)\s*$|^\s*(img|dsc)[_\- ]?\d+\s*$", re.I)


class ProductImageForm(forms.ModelForm):
    """A picture's alt text is what Google Images and screen readers read: reject file names, warn about empty ones."""

    class Meta:
        model = ProductImage
        fields = "__all__"

    def clean(self):
        data = super().clean()
        for alt_field in ("alt_text", "alt_text_en", "alt_text_ar"):
            alt = (data.get(alt_field) or "").strip()
            if alt and FILENAME_ALT.match(alt):
                self.add_error(alt_field, "متن جایگزین (alt) نباید نام فایل باشد؛ تصویر را در یک جمله کوتاه توصیف کنید (مثلاً «ست ورزشی زیتونی، نمای جلو»).")
        return data

    def missing_alt(self):
        """Languages that have a picture but no alt text of their own (the product name is shown instead)."""
        data = getattr(self, "cleaned_data", {})
        pairs = (("image", "alt_text", "فارسی"), ("image_en", "alt_text_en", "English"), ("image_ar", "alt_text_ar", "العربية"))
        return [label for image, alt, label in pairs if data.get(image) and not (data.get(alt) or "").strip()]


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    form = ProductImageForm
    extra = 1
    fields = ("image", "alt_text", "order", "image_en", "alt_text_en", "image_ar", "alt_text_ar")


class SizeChartRowInline(admin.TabularInline):
    model = SizeChartRow
    extra = 1


class VariantInlineFormSet(BaseInlineFormSet):
    """Reject duplicate size/colour rows typed in the same submission."""
    def clean(self):
        super().clean()
        seen = set()
        for form in self.forms:
            if not hasattr(form, "cleaned_data") or form.cleaned_data.get("DELETE") or not form.cleaned_data:
                continue
            key = (form.cleaned_data.get("size"), form.cleaned_data.get("color"))
            if key in seen:
                raise forms.ValidationError("یک ترکیب سایز و رنگ بیش از یک بار وارد شده است.")
            seen.add(key)


class ProductVariantInline(admin.TabularInline):
    model = ProductVariant
    formset = VariantInlineFormSet
    extra = 1
    fields = ("color", "size", "stock", "sku", "is_active")


@admin.register(Size)
class SizeAdmin(admin.ModelAdmin):
    list_display = ("name", "name_en", "name_ar", "order")
    list_editable = ("order",)


@admin.register(Garment)
class GarmentAdmin(admin.ModelAdmin):
    list_display = ("name", "name_en", "name_ar", "order")
    list_editable = ("order",)


@admin.register(Color)
class ColorAdmin(admin.ModelAdmin):
    list_display = ("name", "name_en", "name_ar", "hex_code")


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("__str__", "parent", "order", "is_active")
    list_editable = ("order", "is_active")
    list_filter = ("is_active", "parent")
    search_fields = ("name", "name_en", "name_ar", "slug", "focus_keyword")
    prepopulated_fields = {"slug": ("name",)}
    fieldsets = (
        ("اطلاعات اصلی", {"fields": ("name", "parent", "description", "image", "order", "is_active")}),
        ("ترجمه (انگلیسی / عربی)", {
            "fields": ("name_en", "name_ar", "description_en", "description_ar",
                       "seo_title_en", "seo_title_ar", "meta_description_en", "meta_description_ar"),
            "description": "خالی بگذارید تا متن فارسی نمایش داده شود.",
        }),
        ("سئو", {"fields": ("slug", "seo_title", "meta_description", "focus_keyword")}),
    )


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "sku", "price", "special_price", "discount_percent", "stock_display", "is_active")
    list_filter = ("is_active", "categories", "sizes", "colors", "season", "fabric_stretch", "top_fit", "bottom_fit")
    search_fields = ("name", "name_en", "name_ar", "sku", "slug", "focus_keyword")
    prepopulated_fields = {"slug": ("name",)}
    filter_horizontal = ("categories", "sizes", "colors")
    inlines = [ProductPriceInline, ProductVariantInline, ProductImageInline, SizeChartRowInline]
    actions = ["generate_variants"]
    fieldsets = (
        ("اطلاعات اصلی", {"fields": ("name", "price", "is_active")}),
        ("مشخصات پوشاک", {"fields": ("categories", "sizes", "colors", "piece_count", "fabric", "zipper_type", "hardware_type",
                                  "cuff_type", "fabric_stretch", "top_fit", "bottom_fit", "usage", "season",
                                  "package_weight_g", "production_year", "country_of_origin", "description")}),
        ("تخفیف و قیمت ویژه", {
            "fields": ("discount_percent", "special_price", "sale_starts_at", "sale_ends_at"),
        }),
        ("رسانه", {"fields": ("featured_image", "try_on_video")}),
        ("ترجمه (انگلیسی / عربی)", {
            "fields": ("name_en", "name_ar", "description_en", "description_ar", "fabric_en", "fabric_ar",
                       "zipper_type_en", "zipper_type_ar", "hardware_type_en", "hardware_type_ar",
                       "cuff_type_en", "cuff_type_ar", "usage_en", "usage_ar", "country_of_origin_en", "country_of_origin_ar",
                       "featured_image_en", "featured_image_ar", "seo_title_en", "seo_title_ar", "meta_description_en", "meta_description_ar"),
            "description": "خالی بگذارید تا متن فارسی نمایش داده شود.",
        }),
        ("سئو", {
            "fields": (
                "slug", "sku", "seo_title", "meta_description",
                "focus_keyword", "focus_keyword_synonyms",
                "related_keywords", "related_keywords_synonyms",
            ),
        }),
    )

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        gallery = [f for formset in formsets if formset.model is ProductImage for f in formset.forms
                   if f.has_changed() and not f.cleaned_data.get("DELETE")]
        without_alt = sum(1 for f in gallery if f.missing_alt())
        if without_alt:
            self.message_user(request, f"{without_alt} تصویر گالری متن جایگزین (alt) ندارد؛ به‌جای آن نام محصول نمایش داده می‌شود. "
                                       "برای سئوی تصاویر برای هر عکس یک توضیح کوتاه بنویسید.", messages.WARNING)
        r = auto_variants(form.instance, form.cleaned_data.get("sizes", []), form.cleaned_data.get("colors", []),
                          form.initial.get("sizes", []), form.initial.get("colors", []))
        if r["created"]:
            self.message_user(request, f"{r['created']} ترکیب جدید رنگ/سایز با موجودی ۰ ساخته شد؛ موجودی را در همین صفحه وارد کنید.", messages.INFO)
        if r["kept"]:
            self.message_user(request, f"{r['kept']} ترکیب از سایز/رنگ حذف‌شده هنوز موجودی دارد و نگه داشته شد؛ موجودی‌شان را صفر کنید تا حذف شوند.", messages.WARNING)

    @admin.display(description="موجودی")
    def stock_display(self, obj):
        stock = obj.total_stock
        return "—" if stock is None else stock

    @admin.action(description="ساخت ترکیب‌های رنگ/سایز از روی سایزها و رنگ‌های انتخاب‌شده")
    def generate_variants(self, request, queryset):
        created = sum(p.generate_variants() for p in queryset)
        self.message_user(request, f"{created} ترکیب جدید با موجودی ۰ ساخته شد. موجودی را در صفحه هر محصول وارد کنید.", messages.SUCCESS)


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("product", "name", "stars", "status", "created_at")
    list_filter = ("status", "rating")
    list_editable = ("status",)
    search_fields = ("name", "email", "title", "body", "product__name")
    raw_id_fields = ("product", "user")
    actions = ["approve", "reject"]

    @admin.action(description="تایید نظرهای انتخاب‌شده")
    def approve(self, request, queryset):
        self.message_user(request, f"{queryset.update(status=Review.Status.APPROVED)} نظر تایید شد.", messages.SUCCESS)

    @admin.action(description="رد نظرهای انتخاب‌شده")
    def reject(self, request, queryset):
        self.message_user(request, f"{queryset.update(status=Review.Status.REJECTED)} نظر رد شد.", messages.SUCCESS)