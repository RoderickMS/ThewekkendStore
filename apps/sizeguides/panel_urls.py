from django.urls import path

from . import views

# Se monta en /panel/guias/ (config/urls.py).
app_name = "sizeguides_panel"

urlpatterns = [
    path("", views.guide_list, name="list"),
    path("nueva/", views.guide_form, name="create"),
    path("<int:pk>/", views.guide_form, name="edit"),
    path("<int:pk>/estado/", views.guide_toggle, name="toggle"),
]
