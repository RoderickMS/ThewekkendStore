"""
C04 — Comparación de productos (Etapa 4).

La lista vive en la sesión (sirve también para invitados) con un máximo de
`MAX_ITEMS` productos y todos de la MISMA categoría, según el requisito.
Las reglas se validan en el servidor.
"""
from .filters import base_products

SESSION_KEY = "compare_ids"
MAX_ITEMS = 4


class CompareError(Exception):
    pass


def get_ids(request):
    ids = request.session.get(SESSION_KEY, [])
    return [int(pk) for pk in ids if str(pk).isdigit()]


def _save(request, ids):
    request.session[SESSION_KEY] = ids
    request.session.modified = True


def get_products(request):
    """Productos de la comparación que siguen visibles, en el orden agregado.
    Los que dejaron de estar activos se quitan solos."""
    ids = get_ids(request)
    products = {
        p.pk: p
        for p in base_products()
        .filter(pk__in=ids)
        .select_related("category")
        .prefetch_related("images", "variants", "reviews")
    }
    kept = [pk for pk in ids if pk in products]
    if kept != ids:
        _save(request, kept)
    return [products[pk] for pk in kept]


def add(request, product):
    ids = get_ids(request)
    if product.pk in ids:
        return
    current = get_products(request)
    if current and current[0].category_id != product.category_id:
        raise CompareError(
            f"Solo puedes comparar productos de la misma categoría ({current[0].category.name}). "
            "Vacía la comparación para empezar con otra."
        )
    if len(current) >= MAX_ITEMS:
        raise CompareError(f"Puedes comparar hasta {MAX_ITEMS} productos a la vez.")
    _save(request, [p.pk for p in current] + [product.pk])


def remove(request, product_id):
    _save(request, [pk for pk in get_ids(request) if pk != product_id])


def clear(request):
    _save(request, [])
