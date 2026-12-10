from django.urls import path

from . import views

app_name = "reviews"

urlpatterns = [
    path("producto/<slug:slug>/", views.submit_review, name="submit"),
]
