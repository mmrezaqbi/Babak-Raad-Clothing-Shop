"""Declarative description of every screen of the panel. Add a Resource here and it appears in the menu."""
from dataclasses import dataclass
from typing import Callable, Optional

from django.contrib.auth import get_user_model

from blog.models import Article, ArticleCategory, ArticleImage
from orders.models import Order, ShippingMethod, ShippingRate, SourceRule, TrafficSource
from payments.forms import protect_secrets
from payments.models import PaymentGateway, PaymentSettings, PaymentTransaction
from shop.admin import VariantInlineFormSet
from shop.models import (Category, Color, Product, ProductImage, ProductPrice, ProductVariant, Review, Size,
                         SizeChartRow, Garment)

from .links import LinkPickerWidget
from .models import (AboutFeature, AboutPage, AboutStat, AboutTestimonial, Announcement, FooterColumn, MenuItem,
                     SitePage, SiteSettings, SocialLink)


@dataclass
class Inline:
    model: type
    fields: tuple
    title: str
    extra: int = 1
    formset: Optional[type] = None


@dataclass
class Resource:
    key: str
    model: type
    title: str
    icon: str
    columns: tuple
    fieldsets: tuple = ()
    search: tuple = ()
    filters: tuple = ()
    inlines: tuple = ()
    info: tuple = ()            # read-only sections: ((title, (field, ...)), ...)
    info_tables: tuple = ()     # read-only related rows: ((title, related_name, (field, ...)), ...)
    select: tuple = ()
    can_add: bool = True
    can_delete: bool = True
    singleton: bool = False
    superuser_only: bool = False
    base: Optional[dict] = None       # queryset filter
    fixed: Optional[dict] = None      # values forced on new objects
    locked: Optional[Callable] = None  # obj -> field names that become read-only
    hook: Optional[Callable] = None   # form -> None
    initial: Optional[Callable] = None  # request -> dict
    quick: tuple = ()           # one-click row buttons: ((field, value, label, icon), ...)
    superuser_fields: tuple = ()  # read-only for everyone but superusers

    def queryset(self):
        qs = self.model.objects.all()
        if self.base:
            qs = qs.filter(**self.base)
        return qs.select_related(*self.select) if self.select else qs


LABELS = {"title": "عنوان", "text": "متن", "full_name": "نام کامل", "total_stock": "موجودی", "display_name": "عنوان", "order_number": "سفارش"}

SEO = ("slug", "seo_title", "meta_description", "focus_keyword")
SEO_FULL = SEO[:3] + ("focus_keyword", "focus_keyword_synonyms", "related_keywords", "related_keywords_synonyms")
T3 = lambda b: tuple(f"{b}_{c}" for c in ("fa", "en", "ar"))
EN_AR = lambda *bases: tuple(f"{b}_{c}" for b in bases for c in ("en", "ar"))   # shop translations (Persian = plain field)


def _header_parent(form):
    qs = MenuItem.objects.filter(place="header", parent__isnull=True)
    if form.instance.pk:
        qs = qs.exclude(pk=form.instance.pk)
    form.fields["parent"].queryset = qs


def _link_picker(form, name="url"):
    """Turn the 'url' box (or the field called `name`) into a box + a list of the site's pages and links (dashboard/links.py)."""
    field = form.fields.get(name)
    if field is None:
        return
    field.widget = LinkPickerWidget(attrs={"maxlength": field.max_length})
    field.widget.is_required = field.required
    field.help_text = ("از فهرست زیر یکی از برگه‌ها یا لینک‌های سایت را انتخاب کنید تا آدرسش خودکار پر شود؛ "
                       "یا آدرس دلخواه (کامل، مثل /fa/cart/ یا https://...) را خودتان بنویسید.")


def _header_form(form):
    _header_parent(form)
    _link_picker(form)


def _shipping_method_form(form):
    field = form.fields.get("enabled_languages")
    if field:
        from django import forms
        from orders.models_shipping import LANGUAGE_CHOICES
        form.fields["enabled_languages"] = forms.MultipleChoiceField(
            label=field.label, choices=LANGUAGE_CHOICES, required=True, help_text=field.help_text,
            initial=form.initial.get("enabled_languages", []), widget=forms.SelectMultiple,
        )


RESOURCES = [
    Resource("products", Product, "محصولات", "bi-bag-heart",
             columns=("featured_image", "name", "sku", "price", "discount_percent", ("total_stock", "موجودی"), "is_active"),
             search=("name", "name_en", "name_ar", "sku", "slug", "focus_keyword"), filters=("is_active", "categories"),
             fieldsets=(
                 ("اطلاعات اصلی", ("name", "price", "is_active")),
                 ("مشخصات پوشاک", ("categories", "sizes", "colors", "piece_count", "fabric", "zipper_type", "hardware_type",
                                   "cuff_type", "fabric_stretch", "top_fit", "bottom_fit", "usage", "season",
                                   "package_weight_g", "production_year", "country_of_origin", "description")),
                 ("تخفیف و قیمت ویژه", ("discount_percent", "special_price", "sale_starts_at", "sale_ends_at")),
                 ("رسانه", ("featured_image", "try_on_video")),
                 ("ترجمه (انگلیسی / عربی؛ خالی = متن فارسی)",
                  EN_AR("name", "description", "fabric", "zipper_type", "hardware_type", "cuff_type", "usage", "country_of_origin",
                         "seo_title", "meta_description")),
                 ("تصاویر به تفکیک زبان", ("featured_image_en", "featured_image_ar")),
                 ("سئو", SEO + ("sku", "focus_keyword_synonyms", "related_keywords", "related_keywords_synonyms")),
             ),
             inlines=(
                 Inline(ProductVariant, ("color", "size", "stock", "sku", "is_active"), "موجودی هر رنگ/سایز", 1, VariantInlineFormSet),
                 Inline(ProductPrice, ("currency", "price", "special_price"), "قیمت به ارزهای دیگر", 0),
                 Inline(ProductImage, ("image", "alt_text", "order", "image_en", "alt_text_en", "image_ar", "alt_text_ar"), "گالری تصاویر", 1),
                 Inline(SizeChartRow, ("garment", "size", "chest", "waist", "hip", "shoulder", "sleeve", "length", "note", "order"), "جدول(های) سایزبندی؛ هر تکه یک جدول (ردیف‌های هم‌تکه را با انتخاب «مربوط به تکه» یکی کنید)", 0),
             )),
    Resource("reviews", Review, "نظرات و امتیازها", "bi-chat-square-heart",
             columns=("product", "name", ("stars", "امتیاز"), "status", "created_at"),
             search=("name", "email", "title", "body", "product__name"), filters=("status",), select=("product",),
             can_add=False,
             quick=(("status", "approved", "تایید", "bi-check-lg"), ("status", "rejected", "رد", "bi-x-lg")),
             fieldsets=(
                 ("وضعیت", ("status",)),
                 ("نظر (در صورت نیاز ویرایش کنید)", ("name", "email", "rating", "title", "body")),
             ),
             info=(("اطلاعات ثبت", ("product", "user", "created_at")),)),
    Resource("categories", Category, "دسته‌بندی‌ها", "bi-diagram-3",
             columns=("name", "parent", "order", "is_active"), search=("name", "slug"), filters=("is_active",),
             fieldsets=(("اطلاعات اصلی", ("name", "parent", "description", "image", "order", "is_active")),
                        ("ترجمه (انگلیسی / عربی؛ خالی = متن فارسی)",
                         EN_AR("name", "description", "seo_title", "meta_description")),
                        ("سئو", SEO))),
    Resource("garments", Garment, "تکه‌های لباس (جدول سایز)", "bi-layout-three-columns",
             columns=("name", "name_en", "name_ar", "order"), search=("name", "name_en", "name_ar"),
             fieldsets=(("تکه لباس (مثلاً سویشرت، شلوار، کراپ)", ("name", "order")),
                        ("ترجمه (انگلیسی / عربی؛ خالی = متن فارسی)", EN_AR("name"))),),
    Resource("sizes", Size, "سایزها", "bi-rulers", columns=("name", "order"), search=("name", "name_en", "name_ar"),
             fieldsets=(("سایز", ("name", "order")),
                        ("ترجمه (انگلیسی / عربی؛ خالی = متن فارسی)", EN_AR("name"))),),
    Resource("colors", Color, "رنگ‌ها", "bi-palette2", columns=("name", "hex_code"), search=("name", "name_en", "name_ar"),
             fieldsets=(("رنگ", ("name", "hex_code")),
                        ("ترجمه (انگلیسی / عربی؛ خالی = متن فارسی)", EN_AR("name"))),),

    Resource("orders", Order, "سفارش‌ها", "bi-receipt",
             columns=("number", "full_name", "phone", "total", "currency", "status", "payment_status", "created_at"),
             search=("number", "first_name", "last_name", "phone", "email"),
             filters=("status", "payment_status", "payment_method", "currency", "channel"),
             select=("source",), can_add=False, can_delete=False,
             fieldsets=(("وضعیت", ("status", "payment_status", "payment_method")),
                        ("ارسال و رهگیری", ("tracking_number", "tracking_url", "shipped_at"))),
             locked=lambda o: ("status",) if o.status in Order.EXCLUDED_FROM_REVENUE else (),
             info=(
                 ("مشتری و ارسال", ("full_name", "phone", "email", "country", "province", "city", "address",
                                    "address_line2", "postal_code", "note", "shipping_method_name",
                                    "shipping_delivery_time", "tracking_number", "tracking_url", "shipped_at")),
                 ("مبالغ", ("currency", "subtotal", "discount_total", "shipping_cost", "total", "created_at", "paid_at")),
                 ("منبع ورود", ("source", "channel", "campaign", "referrer_host", "landing_page", "first_source", "first_channel")),
             ),
             info_tables=(("اقلام سفارش", "items", (("product_id", "شناسه محصول"), "product_name", "size_name", "color_name", "quantity", "unit_price")),)),
    Resource("payment-settings", PaymentSettings, "نوع تسویه", "bi-cash-coin", columns=(), singleton=True,
             can_add=False, can_delete=False, superuser_only=True,
             fieldsets=(("نحوهٔ تسویهٔ سفارش‌ها", ("mode", "card_to_card_enabled", "cod_for_foreign_currency")),
                        ("بازگشت از بانک", ("callback_base_url",)))),
    Resource("payment-gateways", PaymentGateway, "درگاه‌های پرداخت", "bi-credit-card", superuser_only=True,
             columns=(("display_name", "عنوان"), "provider", "is_active", "sandbox", "order"),
             filters=("is_active", "provider"), hook=protect_secrets,
             fieldsets=(("درگاه", ("provider", "title", "title_en", "title_ar", "is_active", "order", "sandbox")),
                        ("کدها و کلیدهای دریافتی از درگاه (فقط موارد لازم همان درگاه)",
                         ("merchant_id", "api_key", "terminal_id", "username", "password")))),
    Resource("payment-transactions", PaymentTransaction, "تراکنش‌های بانکی", "bi-arrow-left-right",
             superuser_only=True, can_add=False, can_delete=False, select=("order", "gateway"),
             columns=(("order_number", "سفارش"), "provider", "amount", "status", "ref_id", "created_at"),
             search=("order__number", "ref_id", "authority"), filters=("status", "provider", "sandbox"),
             fieldsets=(("یادداشت", ("admin_note",)),),
             info=(("تراکنش", ("order", "gateway", "provider", "amount", "status", "sandbox", "ref_id", "card_pan",
                                "authority", "message", "created_at", "updated_at")),)),

    Resource("shipping-methods", ShippingMethod, "روش‌های ارسال", "bi-truck",
             columns=("name", "countries", "is_active", "order"),
             search=("name", "name_en", "name_ar", "countries"), filters=("is_active",), hook=_shipping_method_form,
             fieldsets=(
                 ("اطلاعات و ترجمه روش ارسال", ("name", "name_en", "name_ar", "description", "description_en", "description_ar",
                                                "delivery_time", "delivery_time_en", "delivery_time_ar")),
                 ("محدوده و نمایش", ("enabled_languages", "countries", "order", "is_active")),
             ),
             inlines=(Inline(ShippingRate, ("currency", "price", "free_shipping_over", "is_active"),
                             "قیمت و آستانهٔ ارسال رایگان به تفکیک ارز", 1),)),

    Resource("sources", TrafficSource, "منابع ورود", "bi-signpost-split",
             columns=("name", "key", "channel", "is_active", "order"), search=("name", "key"), filters=("channel", "is_active"),
             fieldsets=(("منبع", ("name", "key", "channel", "order", "is_active")),),
             inlines=(Inline(SourceRule, ("match_type", "pattern", "order"), "قوانین تشخیص", 1),)),

    Resource("articles", Article, "مقالات", "bi-journal-richtext",
             columns=("title", "status", "published_at", "author", "noindex"), search=("title", "title_en", "title_ar", "slug", "focus_keyword"),
             filters=("status", "noindex"), select=("author",),
             initial=lambda r: {"author": r.user.pk},
             fieldsets=(
                 ("اطلاعات اصلی", ("title", "status", "published_at", "author", "categories")),
                 ("محتوا", ("excerpt", "content", "featured_image", "featured_image_alt", "related_products")),
                 ("ترجمه (انگلیسی / عربی؛ خالی = متن و تصویر فارسی)",
                  EN_AR("title", "excerpt", "content", "seo_title", "meta_description")
                  + ("featured_image_en", "featured_image_alt_en", "featured_image_ar", "featured_image_alt_ar")),
                 ("سئو", SEO_FULL[:1] + SEO_FULL[1:] + ("canonical_url", "noindex")),
             ),
             inlines=(Inline(ArticleImage, ("image", "alt_text", "caption", "order", "image_en", "alt_text_en", "caption_en", "image_ar", "alt_text_ar", "caption_ar"), "تصاویر داخل متن", 1),)),
    Resource("article-categories", ArticleCategory, "دسته‌بندی مقالات", "bi-folder2-open",
             columns=("name", "parent", "order", "is_active"), search=("name", "slug"), filters=("is_active",),
             fieldsets=(("اطلاعات اصلی", ("name", "parent", "description", "image", "order", "is_active")), ("سئو", SEO))),
    Resource("pages", SitePage, "برگه‌های سایت", "bi-file-earmark-richtext",
             columns=(("title", "عنوان"), "slug", ("public_path", "آدرس در سایت"), "is_active", "updated_at"),
             search=T3("title") + ("slug",), filters=("is_active",),
             fieldsets=(
                 ("اطلاعات اصلی", ("slug", "is_active", "order")),
                 ("عنوان و متن", T3("title") + T3("content") + ("content_is_html",)),
                 ("ظاهر برگه", ("hero_image", "width", "show_title_bar")),
                 ("سئو", T3("meta_description") + ("noindex",)),
             )),

    Resource("settings", SiteSettings, "تنظیمات کلی سایت", "bi-sliders2", columns=(), singleton=True,
             can_add=False, can_delete=False, superuser_fields=("head_code", "body_end_code"),
             fieldsets=(
                 ("نام و لوگو", T3("site_name") + T3("tagline") + ("logo", "show_logo_text", "logo_height", "favicon", "accent_color")),
                 ("هدر", ("topbar_enabled",) + T3("topbar_help_text") + ("show_search", "show_currency_switcher", "show_language_switcher")),
                 ("تماس", ("phone", "email") + T3("address") + T3("working_hours")),
                 ("فوتر", ("footer_logo", "footer_logo_height", "show_footer_logo_text") + T3("footer_about") + T3("copyright") + ("show_template_credit",)),
                 ("سئو و کدهای سفارشی", T3("default_meta_description") + ("og_image", "head_code", "body_end_code")),
                 ("نظرات و امتیازها", ("reviews_login_required",)),
                 ("تعمیر و نگهداری", ("maintenance_mode",) + T3("maintenance_message")),
             )),
    Resource("about", AboutPage, "صفحهٔ درباره ما", "bi-info-circle", columns=(), singleton=True,
             can_add=False, can_delete=False,
             fieldsets=(
                 ("متن اصلی صفحه", T3("badge") + T3("title") + T3("description") + T3("text")),
                 ("بخش ویدیو", ("show_video", "video_image", "video_url")),
                 ("نمایش بخش‌ها", ("show_features", "show_stats", "show_testimonials")),
                 ("سئو", T3("meta_description")),
             ),
             inlines=(
                 Inline(AboutFeature, ("icon",) + T3("title") + T3("text") + ("url", "order", "is_active"),
                        "ویژگی‌ها (سه کارت زیر متن)", 0),
                 Inline(AboutStat, ("icon", "number") + T3("label") + T3("note") + ("order", "is_active"),
                        "آمارها (شمارنده‌ها)", 0),
                 Inline(AboutTestimonial, ("name",) + T3("position") + T3("text") + ("photo", "highlight", "order", "is_active"),
                        "نظرات مشتریان", 0),
             )),
    Resource("header-menu", MenuItem, "منوی هدر", "bi-menu-button-wide",
             columns=("title", "parent", "url", "mega_menu", "order", "is_active"), base={"place": "header"},
             fixed={"place": "header"}, select=("mega_menu",), hook=_header_form,
             fieldsets=(("آیتم منو", ("parent",) + T3("title") + ("url", "mega_menu", "new_tab", "order", "is_active")),)),
    Resource("footer-columns", FooterColumn, "ستون‌های فوتر", "bi-layout-three-columns",
             columns=("title", "order", "is_active"),
             fieldsets=(("ستون", T3("title") + ("order", "is_active")),)),
    Resource("footer-links", MenuItem, "لینک‌های فوتر", "bi-link-45deg",
             columns=("title", "column", "url", "order", "is_active"), base={"place": "footer"}, fixed={"place": "footer"},
             select=("column",), filters=("column",), hook=_link_picker,
             fieldsets=(("لینک", ("column",) + T3("title") + ("url", "new_tab", "order", "is_active")),)),
    Resource("legal-links", MenuItem, "لینک‌های پایین فوتر", "bi-file-earmark-text",
             columns=("title", "url", "order", "is_active"), base={"place": "legal"}, fixed={"place": "legal"},
             hook=_link_picker,
             fieldsets=(("لینک", T3("title") + ("url", "new_tab", "order", "is_active")),)),
    Resource("social", SocialLink, "شبکه‌های اجتماعی", "bi-share",
             columns=("platform", "url", "order", "is_active"),
             fieldsets=(("شبکه", ("platform", "url", "order", "is_active")),)),
    Resource("announcements", Announcement, "اعلان‌های نوار بالا", "bi-megaphone",
             columns=("text", "order", "is_active"),
             fieldsets=(("اعلان", T3("text") + ("order", "is_active")),)),

    Resource("users", get_user_model(), "کاربران", "bi-people", superuser_only=True, can_add=False, can_delete=False,
             columns=("username", "email", "first_name", "last_name", "is_staff", "is_active"),
             search=("username", "email", "first_name", "last_name"), filters=("is_staff", "is_active"),
             fieldsets=(("اطلاعات", ("username", "email", "first_name", "last_name")),
                        ("دسترسی", ("is_active", "is_staff", "is_superuser", "groups")))),
]

REGISTRY = {r.key: r for r in RESOURCES}

GROUPS = [
    ("فروشگاه", "bi-shop", ("products", "reviews", "categories", "sizes", "garments", "colors")),
    ("سفارش‌ها", "bi-box-seam", ("orders", "shipping-methods", "sources")),
    ("پرداخت", "bi-wallet2", ("payment-settings", "payment-gateways", "payment-transactions")),
    ("محتوا", "bi-pen", ("articles", "article-categories", "pages", "about")),
    ("ظاهر سایت", "bi-stars", ("settings", "home-hero", "header-menu", "megamenus", "megamenu-tabs", "megamenu-links", "footer-columns", "footer-links", "legal-links", "social", "announcements")),
    ("کاربران", "bi-person-gear", ("users",)),
]

# ---- deals page (deals/panel.py): page settings ---------------------------------------------------------------
from deals.panel import resources as _deals_resources   # noqa: E402
from . import panel_i18n as _panel_i18n                  # noqa: E402

RESOURCES.extend(_deals_resources(Resource, T3))
REGISTRY.update({r.key: r for r in RESOURCES})
GROUPS.insert(1, ("تخفیف و فروش ویژه", "bi-lightning-charge", ("deals-page",)))
_panel_i18n.TEXTS.update({
    "تخفیف و فروش ویژه": ("Deals & sales", "التخفيضات والعروض"),
    "صفحهٔ تخفیف‌ها": ("Deals page", "صفحة التخفيضات"),
    "انتشار": ("Publishing", "النشر"),
    "بالای صفحه": ("Top of the page", "أعلى الصفحة"),
    "بخش محصولات تخفیف‌خورده": ("Discounted products section", "قسم المنتجات المخفضة"),
    "سئو (موتورهای جستجو و شبکه‌های اجتماعی)": ("SEO (search engines & social)", "السيو (محركات البحث والتواصل)"),
    "نقشهٔ سایت (sitemap.xml)": ("Sitemap (sitemap.xml)", "خريطة الموقع (sitemap.xml)"),
})
_panel_i18n.TEXTS.update({
    "تک‌سایزها": ("Single sizes", "المقاسات المفردة"),
    "دو سایز": ("Two sizes", "مقاسان"),
    "رنگ‌هایی که فقط یک سایزشان موجود است و موجودی سایزهای دیگرشان صفر است.":
        ("Colours with only one size in stock; every other size is at zero.", "ألوان يتوفر منها مقاس واحد فقط وبقية المقاسات نافدة."),
    "رنگ‌هایی که فقط دو سایزشان موجود است و موجودی سایزهای دیگرشان صفر است.":
        ("Colours with only two sizes in stock; every other size is at zero.", "ألوان يتوفر منها مقاسان فقط وبقية المقاسات نافدة."),
    "{n} مورد": ("{n} items", "{n} عنصر"),
    "رنگ": ("Colour", "اللون"),
    "موردی با این شرایط پیدا نشد.": ("Nothing matches.", "لا يوجد ما يطابق."),
    "قیمت تک‌سایز": ("Single-size price", "سعر المقاس الواحد"),
    "متوقف": ("Paused", "متوقف"),
    "در حال بارگذاری…": ("Loading…", "جارٍ التحميل…"),
    "ارتباط با سرور برقرار نشد؛ دوباره تلاش کنید.": ("Could not reach the server. Try again.", "تعذّر الاتصال بالخادم. حاول مرة أخرى."),
    "قیمت اصلی": ("Regular price", "السعر الأصلي"),
    "قیمت فعلی": ("Current price", "السعر الحالي"),
    "ویرایش محصول": ("Edit product", "تعديل المنتج"),
    "ذخیرهٔ قیمت": ("Save price", "حفظ السعر"),
    "حذف قیمت": ("Remove price", "حذف السعر"),
    "قیمت تک‌سایز حذف شود؟": ("Remove the single-size price?", "هل تريد حذف سعر المقاس الواحد؟"),
    "قیمت تک‌سایز ذخیره شد.": ("Single-size price saved.", "تم حفظ سعر المقاس الواحد."),
    "قیمت تک‌سایز حذف شد.": ("Single-size price removed.", "تم حذف سعر المقاس الواحد."),
    "این قیمت متوقف است: موجودی دوباره شارژ شده یا محصول ارزان‌تر شده است. برای فعال‌سازی دوباره ذخیره کنید.":
        ("This price is paused: the colour was restocked or the product became cheaper. Save again to reactivate it.",
         "هذا السعر متوقف: أُعيد تزويد المخزون أو أصبح المنتج أرخص. احفظ مرة أخرى لإعادة تفعيله."),
    "ارز خالی بماند، این مورد در آن ارز در سایت نمایش داده نمی‌شود.":
        ("Leave a currency empty to hide this item for visitors using that currency.", "اترك العملة فارغة لإخفاء هذا العنصر عن زوارها."),
    "قیمت باید بیشتر از صفر باشد.": ("The price must be above zero.", "يجب أن يكون السعر أكبر من صفر."),
    "تعداد رقم اعشار برای این ارز بیش از حد مجاز است.": ("Too many decimal places for this currency.", "خانات عشرية أكثر من المسموح لهذه العملة."),
    "قیمت تک‌سایز باید کمتر از قیمت فعلی محصول باشد.": ("The single-size price must be below the current price.", "يجب أن يكون السعر أقل من السعر الحالي."),
})

# ---- header mega menus (dashboard/megamenu_panel.py) ------------------------------------------------------------
from . import megamenu_panel as _mega_panel             # noqa: E402

RESOURCES.extend(_mega_panel.resources(Resource, Inline, T3, _link_picker))
REGISTRY.update({r.key: r for r in RESOURCES})
for _key, _value in _mega_panel.TEXTS.items():
    _panel_i18n.TEXTS.setdefault(_key, _value)

# ---- home page hero (dashboard/hero_panel.py) -------------------------------------------------------------------
from . import hero_panel as _hero_panel                 # noqa: E402

RESOURCES.extend(_hero_panel.resources(Resource, T3, _link_picker))
REGISTRY.update({r.key: r for r in RESOURCES})
for _key, _value in _hero_panel.TEXTS.items():
    _panel_i18n.TEXTS.setdefault(_key, _value)

# ---- redirects and the 404 report (redirects/panel.py) ----------------------------------------------------------
from redirects import panel as _redirect_panel            # noqa: E402

RESOURCES.extend(_redirect_panel.resources(Resource))
REGISTRY.update({r.key: r for r in RESOURCES})
GROUPS.insert(len(GROUPS) - 1, ("سئو", "bi-graph-up", ("redirects", "not-found")))
for _key, _value in _redirect_panel.TEXTS.items():
    _panel_i18n.TEXTS.setdefault(_key, _value)

# ---- SMS panel (sms/panel.py): settings, templates, log; the "send SMS" screen has its own view -------------------
from sms import panel as _sms_panel                       # noqa: E402

RESOURCES.extend(_sms_panel.resources(Resource))
REGISTRY.update({r.key: r for r in RESOURCES})
GROUPS.insert(len(GROUPS) - 1, ("پیامک", "bi-chat-dots", ("sms-settings", "sms-templates", "sms-log")))
for _key, _value in _sms_panel.TEXTS.items():
    _panel_i18n.TEXTS.setdefault(_key, _value)

# ---- SEO report (searchconsole/): only its texts, the screen has its own view ---------------------------------
from searchconsole.panel import TEXTS as _SEARCH_CONSOLE_TEXTS    # noqa: E402
for _key, _value in _SEARCH_CONSOLE_TEXTS.items():
    _panel_i18n.TEXTS.setdefault(_key, _value)

_panel_i18n.TEXTS.update({
    "روش‌های ارسال": ("Shipping methods", "طرق الشحن"),
    "اطلاعات و ترجمه روش ارسال": ("Shipping method & translations", "طريقة الشحن والترجمات"),
    "محدوده و نمایش": ("Availability & display", "الإتاحة والعرض"),
    "قیمت و آستانهٔ ارسال رایگان به تفکیک ارز": ("Rates and free-shipping thresholds by currency", "الأسعار وحد الشحن المجاني حسب العملة"),
    "زبان‌های فعال": ("Available languages", "اللغات المتاحة"),
    "کشورهای مجاز": ("Allowed countries", "البلدان المسموح بها"),
    "زمان تقریبی تحویل": ("Estimated delivery", "موعد التسليم المتوقع"),
    "زمان تحویل (انگلیسی)": ("Estimated delivery (English)", "موعد التسليم (الإنجليزية)"),
    "زمان تحویل (عربی)": ("Estimated delivery (Arabic)", "موعد التسليم (العربية)"),
    "ارسال و رهگیری": ("Shipping & tracking", "الشحن والتتبع"),
    "نام روش ارسال (ثبت زمان سفارش)": ("Shipping method at order time", "طريقة الشحن وقت الطلب"),
    "زمان تقریبی تحویل (ثبت زمان سفارش)": ("Estimated delivery at order time", "موعد التسليم وقت الطلب"),
    "کد رهگیری مرسوله": ("Tracking number", "رقم التتبع"),
    "لینک رهگیری مرسوله": ("Tracking URL", "رابط التتبع"),
    "زمان تحویل به شرکت حمل": ("Handed to carrier at", "وقت التسليم لشركة الشحن"),
})
