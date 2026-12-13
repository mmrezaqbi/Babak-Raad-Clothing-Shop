from django.urls import path

from . import views

app_name = "fibonacci_api"

urlpatterns = [
    path("ping/", views.ping, name="ping"),
    path("stock/", views.stock, name="stock"),
]
