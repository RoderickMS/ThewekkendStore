from django.urls import path

from . import views

app_name = "coupons"

urlpatterns = [
    path("", views.wallet, name="wallet"),
    path("guardar/", views.wallet_save, name="save"),
    path("<int:pk>/quitar/", views.wallet_remove, name="remove"),
]
