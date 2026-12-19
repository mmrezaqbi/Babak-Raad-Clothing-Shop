from django.urls import path

from . import views

app_name = "tryon"

urlpatterns = [
    # str (not slug): product slugs may be Persian / Arabic
    path("product/<str:slug>/start/", views.start, name="start"),
    path("status/<int:request_id>/", views.status, name="status"),
]
