from django.urls import path

from . import views

app_name = "questions"

urlpatterns = [
    path("producto/<slug:slug>/", views.ask, name="ask"),
]
