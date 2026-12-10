from django.urls import path

from . import views

# Se monta en /panel/preguntas/ (config/urls.py).
app_name = "questions_panel"

urlpatterns = [
    path("", views.panel_list, name="list"),
    path("<int:pk>/", views.panel_moderate, name="moderate"),
]
