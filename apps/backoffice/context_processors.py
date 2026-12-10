from .preview import in_admin_area, is_admin


def admin_mode(request):
    """`admin_area`: el admin está en el panel (cabecera de administración).
    `store_preview`: el admin está recorriendo la tienda (franja «vista de cliente»)."""
    if not is_admin(getattr(request, "user", None)):
        return {"admin_area": False, "store_preview": False}
    admin_area = in_admin_area(request)
    return {"admin_area": admin_area, "store_preview": not admin_area}
