"""Rutas del panel propio. Se montan en /panel/ (config/urls.py), antes que catalog."""
from django.urls import path

from . import views

app_name = "backoffice"

urlpatterns = [
    path("vista-cliente/", views.store_preview_start, name="preview_start"),
    path("vista-cliente/salir/", views.store_preview_stop, name="preview_stop"),
    path("categorias/", views.category_list, name="category_list"),
    path("categorias/nueva/", views.category_form, name="category_create"),
    path("categorias/<int:pk>/", views.category_form, name="category_edit"),
    path("categorias/<int:pk>/estado/", views.category_toggle, name="category_toggle"),
    path("productos/", views.product_list, name="product_list"),
    path("productos/nuevo/", views.product_form, name="product_create"),
    path("productos/<int:pk>/", views.product_form, name="product_edit"),
    path("productos/<int:pk>/estado/", views.product_toggle, name="product_toggle"),
    path("inventario/", views.movement_list, name="movement_list"),
    path("inventario/movimiento/", views.movement_create, name="movement_create"),
    path("cupones/", views.coupon_list, name="coupon_list"),
    path("cupones/nuevo/", views.coupon_form, name="coupon_create"),
    path("cupones/<int:pk>/", views.coupon_form, name="coupon_edit"),
    path("cupones/<int:pk>/estado/", views.coupon_toggle, name="coupon_toggle"),
    path("resenas/", views.review_list, name="review_list"),
    path("resenas/<int:pk>/visibilidad/", views.review_toggle, name="review_toggle"),
]
