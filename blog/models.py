import re

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape, strip_tags
from django.utils.safestring import mark_safe

from config.sanitizer import sanitize_html
from django.utils.text import slugify

from shop.models import localized, localized_file


def split_terms(value):
    """Split a comma / Persian-comma / newline separated string into a clean list."""
    if not value:
        return []
    return [p.strip() for p in re.split(r"[,\u060C\n\r]+", value) if p.strip()]


def unique_slug(model, value, fallback, pk=None, max_len=240):
    base = (slugify(value, allow_unicode=True) or fallback)[:max_len]
    slug, n = base, 2
    qs = model.objects.exclude(pk=pk)
    while qs.filter(slug=slug).exists():
        slug = f"{base}-{n}"
        n += 1
    return slug


# ---------------------------------------------------------------------------
# Article category (hierarchical)
# ---------------------------------------------------------------------------

class ArticleCategory(models.Model):
    name = models.CharField("نام دسته‌بندی", max_length=120)
    slug = models.SlugField(
        "اسلاگ", max_length=150, unique=True, blank=True, allow_unicode=True,
        help_text="خالی بگذارید تا از روی نام ساخته شود.",
    )
    parent = models.ForeignKey(
        "self", verbose_name="دسته والد", null=True, blank=True,
        on_delete=models.PROTECT, related_name="children",
    )
    description = models.TextField("توضیحات", blank=True)
    image = models.ImageField("تصویر", upload_to="blog/categories/", null=True, blank=True)
    order = models.PositiveSmallIntegerField("ترتیب نمایش", default=0)
    is_active = models.BooleanField("فعال", default=True)

    focus_keyword = models.CharField("کلیدواژه کانونی", max_length=120, blank=True)
    seo_title = models.CharField("عنوان سئو", max_length=70, blank=True)
    meta_description = models.CharField("متا دسکریپشن", max_length=320, blank=True)

    created_at = models.DateTimeField("ایجاد", auto_now_add=True)
    updated_at = models.DateTimeField("آخرین ویرایش", auto_now=True)

    class Meta:
        ordering = ["order", "name"]
        verbose_name = "دسته‌بندی مقاله"
        verbose_name_plural = "دسته‌بندی‌های مقالات"

    def __str__(self):
        return " › ".join(c.name for c in self.get_path())

    def clean(self):
        node = self.parent
        while node is not None:
            if self.pk and node.pk == self.pk:
                raise ValidationError({"parent": "یک دسته نمی‌تواند والد خودش یا زیرمجموعه‌اش باشد."})
            node = node.parent

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slug(ArticleCategory, self.name, "category", self.pk, 140)
        super().save(*args, **kwargs)

    def get_path(self):
        path, node = [], self
        while node is not None:
            path.append(node)
            node = node.parent
        return list(reversed(path))

    def get_descendant_ids(self, include_self=True):
        ids = [self.pk] if include_self else []
        frontier = [self.pk]
        while frontier:
            frontier = list(
                ArticleCategory.objects.filter(parent_id__in=frontier).values_list("pk", flat=True)
            )
            ids.extend(frontier)
        return ids

    def all_articles(self):
        """Published articles in this category and all its subcategories."""
        return Article.objects.published().filter(
            categories__in=self.get_descendant_ids()
        ).distinct()

    @property
    def seo_title_or_name(self):
        return self.seo_title or self.name

    @property
    def meta_description_or_excerpt(self):
        return self.meta_description or strip_tags(self.description or "")[:160]


# ---------------------------------------------------------------------------
# Article
# ---------------------------------------------------------------------------

class ArticleQuerySet(models.QuerySet):
    def published(self):
        return self.filter(status=Article.Status.PUBLISHED, published_at__lte=timezone.now())


IMAGE_PLACEHOLDER = re.compile(r"\[\[image:(\d+)\]\]")


class Article(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "پیش‌نویس"
        PUBLISHED = "published", "منتشر شده"

    # --- Required --------------------------------------------------------
    title = models.CharField("عنوان مقاله", max_length=255)

    # --- Content ---------------------------------------------------------
    slug = models.SlugField(
        "اسلاگ", max_length=255, unique=True, blank=True, allow_unicode=True,
        help_text="خالی بگذارید تا از روی عنوان ساخته شود.",
    )
    excerpt = models.TextField("خلاصه مقاله", blank=True)
    content = models.TextField(
        "متن مقاله (HTML)", blank=True,
        help_text=(
            "کد HTML مستقیم ذخیره و هنگام نمایش اجرا می‌شود. "
            "برای درج تصویرهای بارگذاری‌شده در پایین صفحه، از [[image:شناسه]] استفاده کنید."
        ),
    )
    featured_image = models.ImageField(
        "تصویر شاخص", upload_to="blog/featured/", null=True, blank=True,
    )
    featured_image_alt = models.CharField("متن جایگزین تصویر شاخص (alt)", max_length=200, blank=True)
    # --- Translations (empty = the Persian text above is shown) -------------
    title_en = models.CharField("عنوان مقاله (English)", max_length=255, blank=True)
    title_ar = models.CharField("عنوان مقاله (العربية)", max_length=255, blank=True)
    excerpt_en = models.TextField("خلاصه مقاله (English)", blank=True)
    excerpt_ar = models.TextField("خلاصه مقاله (العربية)", blank=True)
    content_en = models.TextField(
        "متن مقاله HTML (English)", blank=True,
        help_text="خالی = متن فارسی نمایش داده می‌شود. [[image:شناسه]] اینجا هم کار می‌کند.",
    )
    content_ar = models.TextField(
        "متن مقاله HTML (العربية)", blank=True,
        help_text="خالی = متن فارسی نمایش داده می‌شود. [[image:شناسه]] اینجا هم کار می‌کند.",
    )
    seo_title_en = models.CharField("عنوان سئو (English)", max_length=70, blank=True)
    seo_title_ar = models.CharField("عنوان سئو (العربية)", max_length=70, blank=True)
    meta_description_en = models.CharField("متا دسکریپشن (English)", max_length=320, blank=True)
    meta_description_ar = models.CharField("متا دسکریپشن (العربية)", max_length=320, blank=True)

    featured_image_en = models.ImageField(
        "تصویر شاخص (English)", upload_to="blog/featured/en/", null=True, blank=True,
        help_text="اختیاری. خالی = تصویر شاخص اصلی نمایش داده می‌شود.",
    )
    featured_image_ar = models.ImageField(
        "تصویر شاخص (العربية)", upload_to="blog/featured/ar/", null=True, blank=True,
        help_text="اختیاری. خالی = تصویر شاخص اصلی نمایش داده می‌شود.",
    )
    featured_image_alt_en = models.CharField("متن جایگزین تصویر شاخص (English)", max_length=200, blank=True)
    featured_image_alt_ar = models.CharField("متن جایگزین تصویر شاخص (العربية)", max_length=200, blank=True)

    categories = models.ManyToManyField(
        ArticleCategory, verbose_name="دسته‌بندی‌ها", blank=True, related_name="articles",
    )
    related_products = models.ManyToManyField(
        "shop.Product", verbose_name="محصولات مرتبط", blank=True, related_name="articles",
    )

    # --- Publishing ------------------------------------------------------
    status = models.CharField("وضعیت", max_length=10, choices=Status.choices, default=Status.DRAFT)
    published_at = models.DateTimeField(
        "زمان انتشار", null=True, blank=True,
        help_text="خالی بگذارید تا هنگام انتشار، زمان فعلی ثبت شود. زمان آینده = انتشار زمان‌بندی‌شده.",
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="نویسنده", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="articles",
    )

    # --- SEO -------------------------------------------------------------
    focus_keyword = models.CharField("کلیدواژه کانونی", max_length=120, blank=True)
    focus_keyword_synonyms = models.TextField(
        "مترادف‌های کلیدواژه کانونی", blank=True, help_text="با ویرگول یا خط جدید جدا کنید.",
    )
    related_keywords = models.TextField(
        "کلمات کلیدی مرتبط", blank=True, help_text="با ویرگول یا خط جدید جدا کنید.",
    )
    related_keywords_synonyms = models.TextField(
        "مترادف کلمات کلیدی مرتبط", blank=True, help_text="با ویرگول یا خط جدید جدا کنید.",
    )
    seo_title = models.CharField("عنوان سئو", max_length=70, blank=True)
    meta_description = models.CharField("متا دسکریپشن", max_length=320, blank=True)
    canonical_url = models.URLField("آدرس کنونیکال", blank=True)
    noindex = models.BooleanField(
        "عدم ایندکس (noindex)", default=False,
        help_text="اگر فعال باشد موتورهای جست‌وجو صفحه را ایندکس نمی‌کنند.",
    )

    created_at = models.DateTimeField("ایجاد", auto_now_add=True)
    updated_at = models.DateTimeField("آخرین ویرایش", auto_now=True)

    objects = ArticleQuerySet.as_manager()

    class Meta:
        ordering = ["-published_at", "-created_at"]
        verbose_name = "مقاله"
        verbose_name_plural = "مقالات"

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slug(Article, self.title, "article", self.pk)
        if self.status == self.Status.PUBLISHED and not self.published_at:
            self.published_at = timezone.now()
        super().save(*args, **kwargs)

    # --- Rendering -------------------------------------------------------
    @property
    def content_html(self):
        """
        Article HTML, ready to render *as HTML* in templates:  {{ article.content_html }}
        [[image:ID]] placeholders are replaced with <figure> blocks built from the
        article's uploaded images. The result is sanitized (config/sanitizer.py): a staff account must not be able to
        plant scripts in an article.
        """
        images = {img.pk: img for img in self.images.all()} if self.pk else {}

        def repl(match):
            img = images.get(int(match.group(1)))
            return img.as_html() if img else ""

        return mark_safe(sanitize_html(IMAGE_PLACEHOLDER.sub(repl, self.localized_content or "")))

    @property
    def plain_text(self):
        return strip_tags(IMAGE_PLACEHOLDER.sub("", self.localized_content or ""))

    # --- Text in the active language (see shop.models.localized) -----------
    @property
    def localized_title(self):
        return localized(self, "title")

    @property
    def localized_excerpt(self):
        return localized(self, "excerpt")

    @property
    def localized_content(self):
        return localized(self, "content")

    @property
    def reading_time_minutes(self):
        words = len(self.plain_text.split())
        return max(1, round(words / 200))

    # --- Images in the active language (see shop.models.localized_file) ---
    @property
    def localized_featured_image(self):
        return localized_file(self, "featured_image")

    @property
    def localized_featured_image_alt(self):
        return localized(self, "featured_image_alt") or self.localized_title

    def get_absolute_url(self):
        return reverse("article_detail", args=[self.slug])

    # --- SEO helpers -----------------------------------------------------
    @property
    def seo_title_or_title(self):
        return localized(self, "seo_title") or self.localized_title

    @property
    def meta_description_or_excerpt(self):
        description = localized(self, "meta_description")
        if description:
            return description
        return (strip_tags(self.localized_excerpt) or self.plain_text)[:160]

    @property
    def focus_keyword_synonyms_list(self):
        return split_terms(self.focus_keyword_synonyms)

    @property
    def related_keywords_list(self):
        return split_terms(self.related_keywords)

    @property
    def related_keywords_synonyms_list(self):
        return split_terms(self.related_keywords_synonyms)

    @property
    def meta_keywords(self):
        terms = (
            ([self.focus_keyword] if self.focus_keyword else [])
            + self.focus_keyword_synonyms_list
            + self.related_keywords_list
            + self.related_keywords_synonyms_list
        )
        return ", ".join(dict.fromkeys(terms))

    @property
    def robots_meta(self):
        return "noindex, nofollow" if self.noindex else "index, follow"


class ArticleImage(models.Model):
    """Extra images to place inside the article body."""
    article = models.ForeignKey(Article, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField("تصویر", upload_to="blog/content/")
    alt_text = models.CharField("متن جایگزین (alt)", max_length=200, blank=True)
    caption = models.CharField("زیرنویس", max_length=250, blank=True)
    image_en = models.ImageField("تصویر (English)", upload_to="blog/content/en/", null=True, blank=True)
    image_ar = models.ImageField("تصویر (العربية)", upload_to="blog/content/ar/", null=True, blank=True)
    alt_text_en = models.CharField("متن جایگزین (English)", max_length=200, blank=True)
    alt_text_ar = models.CharField("متن جایگزین (العربية)", max_length=200, blank=True)
    caption_en = models.CharField("زیرنویس (English)", max_length=250, blank=True)
    caption_ar = models.CharField("زیرنویس (العربية)", max_length=250, blank=True)
    order = models.PositiveSmallIntegerField("ترتیب", default=0)

    class Meta:
        ordering = ["order", "id"]
        verbose_name = "تصویر داخل متن"
        verbose_name_plural = "تصاویر داخل متن"

    def __str__(self):
        return f"{self.article.title} #{self.pk}"

    @property
    def placeholder(self):
        return f"[[image:{self.pk}]]" if self.pk else ""

    @property
    def localized_image(self):
        return localized_file(self, "image")

    def as_html(self):
        """<figure> with the image made for the active language (falls back to the default one)."""
        alt = escape(localized(self, "alt_text") or self.article.localized_title)
        html = f'<figure class="article-figure"><img src="{escape(self.localized_image.url)}" alt="{alt}" loading="lazy" style="max-width:100%;height:auto;">'
        caption = localized(self, "caption")
        if caption:
            html += f"<figcaption>{escape(caption)}</figcaption>"
        return html + "</figure>"