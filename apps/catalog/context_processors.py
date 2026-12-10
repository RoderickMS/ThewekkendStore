from .models import Category


def storefront_nav(request):
    """Categorías raíz activas, disponibles en todos los templates para
    construir la navegación del header (M01)."""
    categories = (
        Category.objects.filter(parent__isnull=True, is_active=True)
        .prefetch_related("children")
        .order_by("order", "name")
    )
    return {"nav_categories": categories}


def compare_summary(request):
    """Cantidad de productos en la comparación (C04), guardada en sesión."""
    from .compare import SESSION_KEY

    session = getattr(request, "session", None)
    ids = session.get(SESSION_KEY, []) if session is not None else []
    return {"compare_count": len(ids)}
