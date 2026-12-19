from django.urls import path
from searchconsole import views as search_console_views
from sms import views as sms_views          # ← اضافه شود

from . import seo_views, views
from searchconsole import views as search_console_views

from . import seo_views, views

app_name = "dashboard"

urlpatterns = [
    path("", views.home, name="home"),
    path("stats/", views.stats, name="stats"),
    path("seo-report/", search_console_views.report, name="seo_report"),
    path("single-sizes/", views.single_sizes, name="single_sizes"),
    path("single-sizes/<int:product_id>/<int:color_id>/", views.single_size_form, name="single_size_form"),
    path("login/", views.PanelLogin.as_view(), name="login"),
    path("logout/", views.panel_logout, name="logout"),
    path("language/", views.set_panel_language, name="language"),
    path("orders/print-address/", views.order_labels, name="order_labels"),
    path("orders/<int:pk>/print-address/", views.order_labels, name="order_label"),
    path("r/<slug:key>/", views.resource_list, name="list"),
    path("r/<slug:key>/new/", views.resource_edit, name="new"),
    path("r/<slug:key>/new/seo/", seo_views.seo_analysis, name="seo_new"),
    path("r/<slug:key>/<int:pk>/seo/", seo_views.seo_analysis, name="seo"),
    path("r/<slug:key>/<int:pk>/", views.resource_edit, name="edit"),
    path("r/<slug:key>/<int:pk>/delete/", views.resource_delete, name="delete"),
    path("r/<slug:key>/<int:pk>/set/<slug:field>/<slug:value>/", views.resource_quick, name="quick"),
    path("single-sizes/<int:product_id>/<int:color_id>/", views.single_size_form, name="single_size_form"),
    path("sms/", sms_views.panel, name="sms"),   # ← اضافه شود؛ «panel» را با نام view واقعی عوض کنید
]