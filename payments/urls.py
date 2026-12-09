from django.urls import path

from . import views

app_name = "payments"

urlpatterns = [
    path("callback/<str:key>/", views.callback, name="callback"),
]
