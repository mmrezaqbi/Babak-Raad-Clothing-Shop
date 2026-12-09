from django.urls import path

from . import views

app_name = "wishlist"

urlpatterns = [
    path("wishlist/", views.wishlist_page, name="list"),
    path("wishlist/toggle/<int:product_id>/", views.wishlist_toggle, name="toggle"),
    path("compare/", views.compare_page, name="compare"),
    path("compare/toggle/<int:product_id>/", views.compare_toggle, name="compare_toggle"),
    path("compare/clear/", views.compare_clear, name="compare_clear"),
]
