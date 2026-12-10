from django.contrib import messages
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from apps.accounts.permissions import customer_required
from apps.catalog.models import Product

from .models import WishlistItem


@customer_required
def wishlist(request):
    items = (
        WishlistItem.objects.filter(user=request.user)
        .select_related("product__category")
        .prefetch_related("product__images", "product__variants")
    )
    return render(request, "wishlist/wishlist.html", {"items": items})


def _safe_next(request, fallback):
    target = request.POST.get("next", "")
    if target and url_has_allowed_host_and_scheme(target, {request.get_host()}, request.is_secure()):
        return target
    return fallback


@require_POST
def toggle(request, product_id):
    """Agrega o quita un producto de favoritos. Un invitado se envía a iniciar
    sesión y vuelve a la ficha del producto."""
    product = get_object_or_404(Product, pk=product_id)
    back = _safe_next(request, product.get_absolute_url())
    if not request.user.is_authenticated:
        messages.info(request, "Inicia sesión para guardar productos en tus favoritos.")
        return redirect_to_login(product.get_absolute_url())
    if request.user.is_admin_role:
        raise PermissionDenied("Los favoritos están disponibles para clientes.")

    item = WishlistItem.objects.filter(user=request.user, product=product).first()
    if item:
        item.delete()
        messages.success(request, f"Quitaste {product.name} de tus favoritos.")
    else:
        if not product.is_active:
            messages.error(request, "Este producto ya no está disponible.")
            return redirect(back)
        WishlistItem.objects.create(user=request.user, product=product)
        messages.success(request, f"Guardaste {product.name} en tus favoritos.")
    return redirect(back)
