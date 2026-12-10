"""
C02 — Productos relacionados (Etapa 4). Recomendación sencilla, sin IA:

1. Relación manual definida en el admin (`Product.related_products`).
2. Productos de la misma categoría.
3. Productos de categorías hermanas (mismo padre).

Siempre se respetan las reglas del catálogo: solo productos activos en
categorías visibles, y nunca el producto actual.
"""
from .filters import base_products


def related_products(product, limit=4):
    visible = base_products().exclude(pk=product.pk)
    picked = []

    def take(queryset):
        for item in queryset.exclude(pk__in=[p.pk for p in picked])[: limit - len(picked)]:
            picked.append(item)

    prefetch = ("images", "variants")
    take(visible.filter(pk__in=product.related_products.all()).select_related("category").prefetch_related(*prefetch).order_by("name"))
    if len(picked) < limit:
        take(visible.filter(category_id=product.category_id).select_related("category").prefetch_related(*prefetch).order_by("-created_at"))
    parent_id = product.category.parent_id
    if len(picked) < limit and parent_id:
        take(
            visible.filter(category__parent_id=parent_id)
            .select_related("category")
            .prefetch_related(*prefetch)
            .order_by("-created_at")
        )
    return picked
