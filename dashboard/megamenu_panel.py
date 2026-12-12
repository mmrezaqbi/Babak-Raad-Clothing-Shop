"""Panel screens of the header mega menus. dashboard/registry.py calls ``resources`` and adds the result to the menu."""
from .models import MegaMenu, MegaMenuColumn, MegaMenuLink, MegaMenuTab


def resources(Resource, Inline, T3, link_picker):
    def tab_form(form):
        link_picker(form, "banner_url")        # the banner button's address: pick a page or type one

    return [
        Resource(
            "megamenus", MegaMenu, "مگامنوها", "bi-grid-3x3-gap",
            columns=("name", "kind", "is_active"), search=("name",), filters=("kind", "is_active"),
            fieldsets=(
                ("اطلاعات اصلی", ("name", "kind", "is_active")),
                ("تنظیمات نمایش", ("products_per_tab", "categories_limit")),
            ),
            inlines=(Inline(MegaMenuTab, ("source",) + T3("title") + ("order", "is_active"), "تب‌های مگامنو", 0),)),
        Resource(
            "megamenu-tabs", MegaMenuTab, "تب‌های مگامنو", "bi-segmented-nav",
            columns=(("display_title", "عنوان"), "menu", "source", "order", "is_active"),
            select=("menu",), filters=("menu", "source", "is_active"), hook=tab_form,
            fieldsets=(
                ("تب", ("menu", "source") + T3("title") + ("order", "is_active")),
                ("بنر کنار لینک‌ها (فقط تب «ستون‌های لینک»)",
                 ("image",) + T3("banner_title") + T3("banner_button") + ("banner_url",)),
            ),
            inlines=(Inline(MegaMenuColumn, T3("title") + ("order", "is_active"),
                            "ستون‌های لینک (فقط تب «ستون‌های لینک»)", 0),)),
        Resource(
            "megamenu-links", MegaMenuLink, "لینک‌های مگامنو", "bi-link-45deg",
            columns=("title", "column", "url", "order", "is_active"),
            search=T3("title") + ("url",), select=("column__tab__menu",), filters=("column",), hook=link_picker,
            fieldsets=(("لینک", ("column",) + T3("title") + ("url", "new_tab", "order", "is_active")),)),
    ]


# (English, Arabic) of every Persian text of the screens above. The Persian text is the key (see panel_i18n.py).
TEXTS = {
    "مگامنوها": ("Mega menus", "القوائم الضخمة"),
    "مگامنو": ("Mega menu", "القائمة الضخمة"),
    "تب‌های مگامنو": ("Mega menu tabs", "تبويبات القائمة الضخمة"),
    "لینک‌های مگامنو": ("Mega menu links", "روابط القائمة الضخمة"),
    "تنظیمات نمایش": ("Display settings", "إعدادات العرض"),
    "تب": ("Tab", "التبويب"),
    "دسته‌بندی‌های فروشگاه": ("Shop categories", "فئات المتجر"),
    "بنر کنار لینک‌ها (فقط تب «ستون‌های لینک»)":
        ("Banner beside the links (“Link columns” tabs only)", "اللافتة بجانب الروابط (لتبويبات «أعمدة الروابط» فقط)"),
    "ستون‌های لینک (فقط تب «ستون‌های لینک»)":
        ("Link columns (“Link columns” tabs only)", "أعمدة الروابط (لتبويبات «أعمدة الروابط» فقط)"),
    # fields
    "نام مگامنو (فقط در پنل دیده می‌شود)": ("Mega menu name (only shown in the panel)", "اسم القائمة (يظهر في اللوحة فقط)"),
    "نوع": ("Type", "النوع"),
    "نوع ۱ — تب‌های محصول و دسته‌بندی (خودکار از فروشگاه)":
        ("Type 1 — product and category tabs (automatic, from the shop)", "النوع ١ — تبويبات المنتجات والفئات (تلقائي من المتجر)"),
    "نوع ۲ — تب‌ها با ستون‌های لینک و بنر (دستی)":
        ("Type 2 — tabs with link columns and a banner (manual)", "النوع ٢ — تبويبات بأعمدة روابط ولافتة (يدوي)"),
    "نوع ۱: کارت محصول‌ها و دسته‌بندی‌ها خودکار از فروشگاه خوانده می‌شوند. نوع ۲: ستون‌های لینک و بنر را خودتان وارد می‌کنید.":
        ("Type 1: product cards and categories are read from the shop automatically. Type 2: you enter the link columns and the banner yourself.",
         "النوع ١: تُقرأ بطاقات المنتجات والفئات تلقائيًا من المتجر. النوع ٢: تُدخل أعمدة الروابط واللافتة بنفسك."),
    "تعداد محصول در هر تب": ("Products per tab", "عدد المنتجات في كل تبويب"),
    "فقط نوع ۱ (۱ تا ۸).": ("Type 1 only (1 to 8).", "النوع ١ فقط (من ١ إلى ٨)."),
    "تعداد ستون دسته‌بندی": ("Category columns", "عدد أعمدة الفئات"),
    "فقط نوع ۱؛ تب دسته‌بندی‌ها (۱ تا ۶).": ("Type 1 only; the categories tab (1 to 6).", "النوع ١ فقط؛ تبويب الفئات (من ١ إلى ٦)."),
    "محتوای تب": ("Tab content", "محتوى التبويب"),
    "پرفروش‌ها (محصولات ویژه)": ("Best sellers (featured products)", "الأكثر مبيعًا (منتجات مميزة)"),
    "تازه‌ها": ("New arrivals", "وصل حديثًا"),
    "تخفیف‌ها": ("Sale", "التخفيضات"),
    "دسته‌بندی‌ها (خودکار)": ("Categories (automatic)", "الفئات (تلقائي)"),
    "ستون‌های لینک (دستی)": ("Link columns (manual)", "أعمدة الروابط (يدوي)"),
    "مگامنوی نوع ۱: پرفروش‌ها، تازه‌ها، تخفیف‌ها یا دسته‌بندی‌ها. مگامنوی نوع ۲: «ستون‌های لینک».":
        ("Type 1 menus: best sellers, new arrivals, sale or categories. Type 2 menus: “Link columns”.",
         "قوائم النوع ١: الأكثر مبيعًا أو وصل حديثًا أو التخفيضات أو الفئات. قوائم النوع ٢: «أعمدة الروابط»."),
    "عنوان تب": ("Tab title", "عنوان التبويب"),
    "خالی = عنوان پیش‌فرض (مثلاً «تازه‌ها»). برای تب لینک‌ها حتماً پر شود.":
        ("Empty = the default title (e.g. “New arrivals”). Required for link tabs.",
         "فارغ = العنوان الافتراضي (مثل «وصل حديثًا»). مطلوب لتبويبات الروابط."),
    "تصویر بنر کنار لینک‌ها": ("Banner image beside the links", "صورة اللافتة بجانب الروابط"),
    "فقط تب «ستون‌های لینک». خالی = بنر نمایش داده نمی‌شود.":
        ("“Link columns” tabs only. Empty = no banner.", "لتبويبات «أعمدة الروابط» فقط. فارغ = بلا لافتة."),
    "متن روی بنر": ("Banner text", "نص اللافتة"),
    "هر خط یک سطر در بنر.": ("Each line is one line on the banner.", "كل سطر يظهر في سطر على اللافتة."),
    "متن دکمهٔ بنر": ("Banner button text", "نص زر اللافتة"),
    "خالی = «همین حالا بخرید».": ("Empty = “Shop Now”.", "فارغ = «تسوّق الآن»."),
    "آدرس دکمهٔ بنر": ("Banner button address", "عنوان زر اللافتة"),
    "خالی = دکمه نمایش داده نمی‌شود.": ("Empty = no button.", "فارغ = بلا زر."),
    "عنوان ستون": ("Column title", "عنوان العمود"),
    "آدرس کامل، مسیر مثل /fa/cart/، یا نام URL مثل cart:detail":
        ("Full address, a path such as /fa/cart/, or a URL name such as cart:detail",
         "عنوان كامل أو مسار مثل /fa/cart/ أو اسم URL مثل cart:detail"),
    "اختیاری. اگر یک مگامنو انتخاب شود، با رفتن موس روی این آیتم (در موبایل: با لمس فلش آن) مگامنو باز می‌شود. فقط برای آیتم‌های اصلی هدر که زیرمنو ندارند.":
        ("Optional. If a mega menu is chosen, it opens when the mouse is over this item (on a phone: when its arrow is tapped). "
         "Only for main header items without submenus.",
         "اختياري. إذا اخترت قائمة ضخمة فتُفتح عند تمرير الفأرة فوق هذا العنصر (في الجوال: بلمس السهم). "
         "للعناصر الرئيسية في الترويسة التي لا تحتوي قوائم فرعية فقط."),
    # validation messages
    "مگامنو فقط برای آیتم‌های اصلی هدر ممکن است.":
        ("A mega menu is only possible for main header items.", "القائمة الضخمة ممكنة لعناصر الترويسة الرئيسية فقط."),
    "این آیتم زیرمنو دارد؛ زیرمنوها را حذف کنید یا مگامنو را خالی بگذارید.":
        ("This item has submenus; delete them or leave the mega menu empty.",
         "لهذا العنصر قوائم فرعية؛ احذفها أو اترك القائمة الضخمة فارغة."),
    "برای تب لینک‌ها حداقل یک عنوان لازم است.":
        ("A link tab needs at least one title.", "يحتاج تبويب الروابط إلى عنوان واحد على الأقل."),
}
