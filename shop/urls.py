from django.urls import path

from . import views

app_name = "shop"

urlpatterns = [
    path("shop/", views.shop_list, name="list"),
    # str (not slug): product slugs may be Persian / Arabic (allow_unicode)
    path("product/<str:slug>/", views.product_detail, name="product"),
]
