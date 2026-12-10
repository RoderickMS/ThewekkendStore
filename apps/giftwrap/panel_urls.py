from django.urls import path

from . import views

# Se monta en /panel/empaques/ (config/urls.py).
app_name = "giftwrap_panel"

urlpatterns = [
    path("", views.option_list, name="list"),
    path("nuevo/", views.option_form, name="create"),
    path("<int:pk>/", views.option_form, name="edit"),
    path("<int:pk>/estado/", views.option_toggle, name="toggle"),
]
