from django.urls import path

from . import views

app_name = "orders"

urlpatterns = [
    path("checkout/", views.checkout, name="checkout"),
    path("<str:token>/confirmation/", views.confirmation, name="confirmation"),
    path("<str:token>/pay/", views.pay, name="pay"),
]
