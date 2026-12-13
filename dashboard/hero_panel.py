"""Panel screen of the home page hero. dashboard/registry.py calls ``resources`` and adds the result to the menu."""
from .models import HomeHeroSettings


def resources(Resource, T3, link_picker):
    def form_hook(form):
        link_picker(form, "primary_url")
        link_picker(form, "secondary_url")

    return [
        Resource(
            "home-hero", HomeHeroSettings, "هیرو سکشن صفحهٔ اصلی", "bi-window-desktop", columns=(), singleton=True,
            can_add=False, can_delete=False, hook=form_hook,
            fieldsets=(
                ("محصولات نمایشی", ("featured_product", "second_product", "third_product")),
                ("متن‌ها", ("is_enabled",) + T3("title") + T3("description")),
                ("دکمه‌ها", T3("primary_text") + ("primary_url",) + T3("secondary_text") + ("secondary_url",)),
                ("ویژگی‌ها و ظاهر",
                 ("show_features", "feature1_icon") + T3("feature1_text") + ("feature2_icon",) + T3("feature2_text")
                 + ("feature3_icon",) + T3("feature3_text") + ("show_floating_icons",)),
            )),
    ]


# (English, Arabic) of every Persian text of the screen above. The Persian text is the key (see panel_i18n.py).
TEXTS = {
    "هیرو سکشن صفحهٔ اصلی": ("Home page hero", "القسم الرئيسي للصفحة الأولى"),
    "محصولات نمایشی": ("Showcased products", "المنتجات المعروضة"),
    "متن‌ها": ("Texts", "النصوص"),
    "دکمه‌ها": ("Buttons", "الأزرار"),
    "ویژگی‌ها و ظاهر": ("Features & appearance", "المزايا والمظهر"),
    "نمایش هیرو سکشن": ("Show the hero section", "عرض القسم الرئيسي"),
    "محصول اول (کارت بزرگ)": ("First product (large card)", "المنتج الأول (البطاقة الكبيرة)"),
    "محصول دوم (کارت کوچک)": ("Second product (small card)", "المنتج الثاني (بطاقة صغيرة)"),
    "محصول سوم (کارت کوچک)": ("Third product (small card)", "المنتج الثالث (بطاقة صغيرة)"),
    "خالی = انتخاب خودکار (پرفروش‌ترین محصول).":
        ("Empty = automatic (the best seller).", "فارغ = اختيار تلقائي (الأكثر مبيعًا)."),
    "خالی = انتخاب خودکار (از جدیدترین محصولات).":
        ("Empty = automatic (from the newest products).", "فارغ = اختيار تلقائي (من أحدث المنتجات)."),
    "عنوان اصلی": ("Main title", "العنوان الرئيسي"),
    "توضیح زیر عنوان": ("Text under the title", "النص تحت العنوان"),
    "خالی = متن پیش‌فرض قالب.": ("Empty = the template's default text.", "فارغ = النص الافتراضي للقالب."),
    "متن دکمهٔ اول": ("First button text", "نص الزر الأول"),
    "آدرس دکمهٔ اول": ("First button address", "عنوان الزر الأول"),
    "متن دکمهٔ دوم": ("Second button text", "نص الزر الثاني"),
    "آدرس دکمهٔ دوم": ("Second button address", "عنوان الزر الثاني"),
    "نمایش سه ویژگی زیر دکمه‌ها": ("Show the three features under the buttons", "عرض المزايا الثلاث تحت الأزرار"),
    "آیکون ویژگی اول": ("First feature icon", "أيقونة الميزة الأولى"),
    "آیکون ویژگی دوم": ("Second feature icon", "أيقونة الميزة الثانية"),
    "آیکون ویژگی سوم": ("Third feature icon", "أيقونة الميزة الثالثة"),
    "متن ویژگی اول": ("First feature text", "نص الميزة الأولى"),
    "متن ویژگی دوم": ("Second feature text", "نص الميزة الثانية"),
    "متن ویژگی سوم": ("Third feature text", "نص الميزة الثالثة"),
    "نمایش آیکون‌های شناور کنار محصولات": ("Show the floating icons beside the products", "عرض الأيقونات العائمة بجانب المنتجات"),
    "این محصول قبلاً انتخاب شده است؛ سه محصول متفاوت انتخاب کنید.":
        ("This product is already selected; pick three different products.", "هذا المنتج محدد مسبقًا؛ اختر ثلاثة منتجات مختلفة."),
}
