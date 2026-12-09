from django.urls import path

from . import account_views, views

app_name = "accounts"

urlpatterns = [
    path("login/", views.login_view, name="login"),
    path("register/", views.register_view, name="register"),
    path("logout/", views.logout_view, name="logout"),

    # Customer account page (templates/account.html) and the actions behind its tabs
    path("", account_views.account_page, name="account"),
    path("profile/", account_views.profile_update, name="profile_update"),
    path("preferences/", account_views.preferences_update, name="preferences_update"),
    path("password/", account_views.password_change, name="password_change"),
    path("delete/", account_views.account_delete, name="account_delete"),
    path("addresses/add/", account_views.address_add, name="address_add"),
    path("addresses/<int:pk>/edit/", account_views.address_edit, name="address_edit"),
    path("addresses/<int:pk>/delete/", account_views.address_delete, name="address_delete"),
    path("addresses/<int:pk>/default/", account_views.address_default, name="address_default"),
    path("reviews/<int:pk>/edit/", account_views.review_edit, name="review_edit"),
    path("reviews/<int:pk>/delete/", account_views.review_delete, name="review_delete"),
    path("orders/<int:pk>/reorder/", account_views.order_reorder, name="order_reorder"),
    path("wishlist/add-all/", account_views.wishlist_add_all, name="wishlist_add_all"),
]