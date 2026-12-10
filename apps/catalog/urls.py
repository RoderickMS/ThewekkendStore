from django.urls import path

from . import views

app_name = "catalog"

urlpatterns = [
    path("", views.home, name="home"),
    path("panel/", views.panel_home, name="panel_home"),
    path("tienda/", views.shop, name="shop"),
    path("buscar/", views.search, name="search"),
    path("buscar/sugerencias/", views.search_suggestions, name="search_suggestions"),
    path("categoria/<slug:slug>/", views.category_detail, name="category_detail"),
    path("producto/<slug:slug>/", views.product_detail, name="product_detail"),
    # C04 (Etapa 4)
    path("comparar/", views.compare_view, name="compare"),
    path("comparar/agregar/<int:product_id>/", views.compare_add, name="compare_add"),
    path("comparar/quitar/<int:product_id>/", views.compare_remove, name="compare_remove"),
    path("comparar/vaciar/", views.compare_clear, name="compare_clear"),
]