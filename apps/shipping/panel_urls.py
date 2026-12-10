from django.urls import path

from . import views

# Se monta en /panel/envios/ (config/urls.py).
app_name = "shipping_panel"

urlpatterns = [
    path("", views.zone_list, name="list"),
    path("nueva/", views.zone_form, name="create"),
    path("<int:pk>/", views.zone_form, name="edit"),
    path("<int:pk>/estado/", views.zone_toggle, name="toggle"),
]
