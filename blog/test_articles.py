from django.test import TestCase
from django.utils import timezone

from .models import Article, ArticleCategory


class ArticlePagesTests(TestCase):
    def setUp(self):
        self.news = ArticleCategory.objects.create(name="اخبار", slug="news")
        self.first = self.make("مقالهٔ اول", "first", self.news)
        self.second = self.make("مقالهٔ دوم", "second", self.news)
        self.make("پیش‌نویس", "draft", status=Article.Status.DRAFT)

    def make(self, title, slug, category=None, status=Article.Status.PUBLISHED):
        article = Article.objects.create(title=title, slug=slug, status=status, published_at=timezone.now())
        if category:
            article.categories.add(category)
        return article

    def test_list_in_every_language_without_drafts(self):
        for lang in ("fa", "en", "ar"):
            response = self.client.get(f"/{lang}/articles/")
            self.assertContains(response, f"/{lang}/article/first/")
            self.assertNotContains(response, "/article/draft/")

    def test_category_filter_is_noindex(self):
        self.make("بدون دسته", "loose")
        response = self.client.get("/fa/articles/?category=news")
        self.assertContains(response, "/fa/article/first/")
        self.assertNotContains(response, "/fa/article/loose/")
        self.assertContains(response, "noindex, follow")

    def test_home_and_detail_link_to_articles(self):
        self.assertContains(self.client.get("/fa/"), 'id="latest-articles"')
        response = self.client.get("/fa/article/first/")
        self.assertContains(response, "/fa/articles/")
        self.assertContains(response, "/fa/article/second/")

    def test_sitemap(self):
        xml = self.client.get("/sitemap.xml").content.decode()
        self.assertIn("/fa/articles/", xml)
        self.assertIn("/fa/article/first/", xml)
