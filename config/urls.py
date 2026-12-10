from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("cuenta/", include("apps.accounts.urls")),
    path("carrito/", include("apps.carts.urls")),
    path("pedidos/", include("apps.orders.urls")),
    path("pagos/", include("apps.payments.urls")),
    # Etapa 4: favoritos (S06) y reseñas (C03)
    path("favoritos/", include("apps.wishlist.urls")),
    path("resenas/", include("apps.reviews.urls")),
    # Panel administrativo (M19, M21). Van antes que catalog, que define /panel/.
    path("panel/pedidos/", include("apps.orders.panel_urls")),
    path("panel/stock/", include("apps.inventory.urls")),
    # Etapa 5: preguntas (cliente) y panel de envíos, empaques, preguntas y guías
    path("preguntas/", include("apps.questions.urls")),
    path("mis-cupones/", include("apps.coupons.urls")),  # extra: billetera de cupones
    path("panel/envios/", include("apps.shipping.panel_urls")),
    path("panel/empaques/", include("apps.giftwrap.panel_urls")),
    path("panel/preguntas/", include("apps.questions.panel_urls")),
    path("panel/guias/", include("apps.sizeguides.panel_urls")),
    # Panel propio de catálogo, inventario, cupones y reseñas (reemplaza el uso diario de /admin/)
    path("panel/", include("apps.backoffice.urls")),
    path("", include("apps.catalog.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
