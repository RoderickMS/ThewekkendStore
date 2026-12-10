from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_POST

from apps.accounts.permissions import customer_required
from apps.catalog.models import Product

from .forms import ReviewForm
from .models import Review
from .services import can_review


@customer_required
@require_POST
def submit_review(request, slug):
    """Crea o actualiza la reseña del cliente (C03). La regla de "pedido
    entregado" se valida aquí, en el servidor, aunque se fuerce el POST."""
    product = get_object_or_404(Product, slug=slug, is_active=True)
    if not can_review(request.user, product):
        raise PermissionDenied("Solo puedes reseñar productos de pedidos entregados.")
    instance = Review.objects.filter(product=product, user=request.user).first()
    form = ReviewForm(request.POST, instance=instance)
    if form.is_valid():
        review = form.save(commit=False)
        review.product = product
        review.user = request.user
        review.save()
        messages.success(request, "¡Gracias! Tu reseña quedó publicada." if instance is None else "Tu reseña fue actualizada.")
    else:
        for errors in form.errors.values():
            for error in errors:
                messages.error(request, error)
    return redirect(f"{product.get_absolute_url()}#resenas")
