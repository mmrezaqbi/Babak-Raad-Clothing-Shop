from django.urls import path
from .views import about_page, article_detail, article_list, homePage, search_results, search_suggest, site_page

urlpatterns = [
    path('' , homePage , name="home"),
    path('about/', about_page, name="about"),
    path('search/', search_results, name="search"),
    path('search/suggest/', search_suggest, name="search_suggest"),
    # str (not slug): article / page slugs may be Persian / Arabic (allow_unicode)
    path('articles/', article_list, name="article_list"),
    path('article/<str:slug>/', article_detail, name="article_detail"),
    path('p/<str:slug>/', site_page, name="site_page"),
]
