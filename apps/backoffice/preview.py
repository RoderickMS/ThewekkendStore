"""
«Vista de cliente» para administradores.

El administrador entra directo al panel (`/panel/`): la portada de la tienda
lo redirige allí. Si quiere revisar cómo ve la tienda un cliente, usa el botón
«ver tienda como cliente», que activa este modo en su sesión; mientras dura,
cada página de la tienda muestra una franja para volver al panel.

Es solo una marca en la sesión del propio administrador: no cambia permisos
ni lo que ven los clientes.
"""
SESSION_KEY = "store_preview"
PANEL_PREFIX = "/panel/"


def is_admin(user) -> bool:
    return bool(user and user.is_authenticated and getattr(user, "is_admin_role", False))


def preview_active(request) -> bool:
    return bool(request.session.get(SESSION_KEY))


def start_preview(request):
    request.session[SESSION_KEY] = True


def stop_preview(request):
    request.session.pop(SESSION_KEY, None)


def in_admin_area(request) -> bool:
    return request.path.startswith(PANEL_PREFIX)
