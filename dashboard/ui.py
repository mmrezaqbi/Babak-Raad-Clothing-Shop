"""UI helpers of the panel: media widget with live preview, tab icons / short titles, extra panel texts."""
import os
import re

from django import forms
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from . import panel_i18n
from .panel_i18n import t

panel_i18n.TEXTS.update({
    "بخش‌های فرم": ("Form sections", "أقسام النموذج"),
    "انتخاب یا رها کردن تصویر": ("Choose or drop an image", "اختر صورة أو أفلتها هنا"),
    "انتخاب یا رها کردن فایل": ("Choose or drop a file", "اختر ملفاً أو أفلته هنا"),
    "حذف تصویر": ("Remove image", "حذف الصورة"),
    "حذف فایل": ("Remove file", "حذف الملف"),
    "فایل جدید انتخاب شد؛ با «ذخیره» جایگزین فایل فعلی می‌شود.":
        ("New file selected; it replaces the current one when you save.", "تم اختيار ملف جديد؛ سيحل محل الحالي عند الحفظ."),
    "با «ذخیره»، فایل فعلی حذف می‌شود.":
        ("The current file is removed when you save.", "سيتم حذف الملف الحالي عند الحفظ."),
    "تغییرات ذخیره‌نشده": ("Unsaved changes", "تغييرات غير محفوظة"),
    "جست‌وجو در گزینه‌ها…": ("Filter options…", "ابحث في الخيارات…"),
    "بستن منو": ("Close menu", "إغلاق القائمة"),
    "ردیفی ثبت نشده؛ با «ردیف جدید» اضافه کنید.":
        ("No rows yet. Add one with “New row”.", "لا توجد صفوف بعد. أضف صفاً جديداً."),
    "بدون فایل": ("No file", "بدون ملف"),
    "ذخیره (Ctrl+S)": ("Save (Ctrl+S)", "حفظ (Ctrl+S)"),
})

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".avif", ".svg", ".bmp", ".ico"}
VIDEO_EXT = {".mp4", ".webm", ".mov", ".m4v", ".ogv"}


def media_kind(name):
    ext = os.path.splitext(str(name or ""))[1].lower()
    return "image" if ext in IMAGE_EXT else "video" if ext in VIDEO_EXT else "file"


class MediaInput(forms.ClearableFileInput):
    """File input that shows the current image / video / file and a live preview of the newly chosen one.

    Same form contract as ClearableFileInput (``<name>`` + ``<name>-clear``), so no view or model code changes.
    The markup is enhanced by ``panel.js`` (``[data-media]``): preview, drag & drop, "choose or clear" exclusivity.
    """
    template_name = "django/forms/widgets/file.html"      # the bare <input type=file>; the rest is drawn below

    def __init__(self, attrs=None, kind="file"):
        super().__init__(attrs)
        self.kind = kind
        self.attrs.setdefault("class", "imgf-input")
        if kind == "image":
            self.attrs.setdefault("accept", "image/*")

    def render(self, name, value, attrs=None, renderer=None):
        bare = super().render(name, None, attrs, renderer)
        url = ""
        filename = ""
        if value and not isinstance(value, str):
            try:
                url = value.url
            except (ValueError, AttributeError):
                url = ""
            filename = os.path.basename(getattr(value, "name", "") or "")
        kind = self.kind if self.kind != "file" else media_kind(filename)
        if url and kind == "image":
            preview = format_html('<a href="{0}" target="_blank" rel="noopener"><img src="{0}" alt="" loading="lazy"></a>', url)
        elif url and kind == "video":
            preview = format_html('<video src="{}" controls preload="metadata" muted playsinline></video>', url)
        elif url:
            preview = format_html('<a class="imgf-ph" href="{}" target="_blank" rel="noopener"><i class="bi bi-file-earmark-text"></i></a>', url)
        else:
            preview = mark_safe('<span class="imgf-ph"><i class="bi bi-image"></i></span>')
        clear = ""
        if url and not self.is_required:
            cname = self.clear_checkbox_name(name)
            cid = self.clear_checkbox_id(cname)
            clear = format_html(
                '<label class="imgf-clear" for="{}"><input type="checkbox" name="{}" id="{}"><i class="bi bi-trash"></i><span>{}</span></label>',
                cid, cname, cid, t("حذف تصویر" if self.kind == "image" else "حذف فایل"))
        drop = t("انتخاب یا رها کردن تصویر" if self.kind == "image" else "انتخاب یا رها کردن فایل")
        return format_html(
            '<div class="imgf" data-media data-t-picked="{}" data-t-removed="{}">'
            '<div class="imgf-prev">{}</div>'
            '<div class="imgf-side">'
            '<label class="imgf-drop"><i class="bi bi-cloud-arrow-up"></i><span>{}</span>{}</label>'
            '<div class="imgf-meta" data-current="{}">{}</div>'
            '<div class="imgf-note" role="status" aria-live="polite"></div>{}'
            '</div></div>',
            t("فایل جدید انتخاب شد؛ با «ذخیره» جایگزین فایل فعلی می‌شود."), t("با «ذخیره»، فایل فعلی حذف می‌شود."),
            preview, drop, bare, filename, filename, clear)


# --- tab titles ---------------------------------------------------------------------------------------------
_ICONS = (
    ("بنر", "bi-image"), ("لینک", "bi-link-45deg"), ("ستون", "bi-layout-three-columns"),
    ("ترجمه", "bi-translate"), ("سئو", "bi-search"), ("تخفیف", "bi-percent"), ("موجودی", "bi-boxes"),
    ("قیمت", "bi-cash-coin"), ("سایز", "bi-rulers"), ("گالری", "bi-images"), ("تصاویر", "bi-images"),
    ("تصویر", "bi-image"), ("رسانه", "bi-play-btn"), ("لوگو", "bi-image"), ("ظاهر", "bi-palette2"),
    ("مشخصات", "bi-list-check"), ("تماس", "bi-telephone"), ("هدر", "bi-layout-text-window"),
    ("فوتر", "bi-layout-text-window-reverse"), ("محتوا", "bi-file-earmark-richtext"), ("متن", "bi-card-text"),
    ("نمایش", "bi-eye"), ("دسترسی", "bi-shield-check"), ("وضعیت", "bi-toggles"), ("نظر", "bi-chat-square-heart"),
    ("ویدیو", "bi-camera-video"), ("درگاه", "bi-credit-card"), ("کد", "bi-code-slash"), ("تعمیر", "bi-tools"),
    ("آمار", "bi-bar-chart"), ("ویژگی", "bi-stars"), ("اصلی", "bi-card-text"), ("اطلاعات", "bi-card-text"),
)


def section_icon(title):
    """Bootstrap icon for a fieldset / inline title written in Persian (the registry's own wording)."""
    for word, icon in _ICONS:
        if word in str(title):
            return icon
    return "bi-sliders"


def short_title(title):
    """Tab label: long titles like 'جدول سایزبندی؛ هر تکه...' or 'X (a note)' are cut before the explanation."""
    head = re.split(r"\s\(|[؛;:]", str(title))[0].strip()
    return head or str(title)
