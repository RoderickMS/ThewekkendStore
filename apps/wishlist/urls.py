from django.urls import path

from . import views

app_name = "wishlist"

urlpatterns = [
    path("", views.wishlist, name="list"),
    path("<int:product_id>/alternar/", views.toggle, name="toggle"),
]
