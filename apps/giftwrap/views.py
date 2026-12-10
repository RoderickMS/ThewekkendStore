"""Panel de opciones de empaque de regalo (solo administradores, T05)."""
from django.contrib import messages
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.accounts.permissions import admin_required

from .forms import GiftWrapOptionForm
from .models import GiftWrapOption


@admin_required
def option_list(request):
    options = GiftWrapOption.objects.annotate(order_count=Count("orders")).order_by("order", "price", "name")
    return render(request, "giftwrap/panel_option_list.html", {"options": options, "panel_section": "giftwrap"})


@admin_required
def option_form(request, pk=None):
    option = get_object_or_404(GiftWrapOption, pk=pk) if pk else None
    form = GiftWrapOptionForm(request.POST or None, instance=option)
    if request.method == "POST":
        if form.is_valid():
            saved = form.save()
            messages.success(request, f"Empaque «{saved.name}» guardado.")
            return redirect("giftwrap_panel:list")
        messages.error(request, "Revisa los campos marcados.")
    return render(
        request,
        "panel/form_page.html",
        {
            "form": form,
            "title": f"editar empaque: {option.name}" if option else "nuevo empaque de regalo",
            "intro": "El costo del empaque se suma al total del pedido. Los pedidos ya creados "
            "conservan el empaque y el costo que se les aplicó.",
            "back_url": reverse("giftwrap_panel:list"),
            "panel_section": "giftwrap",
        },
    )


@admin_required
@require_POST
def option_toggle(request, pk):
    option = get_object_or_404(GiftWrapOption, pk=pk)
    option.is_active = not option.is_active
    option.save(update_fields=["is_active", "updated_at"])
    state = "activado" if option.is_active else "desactivado: ya no se ofrece en el checkout"
    messages.success(request, f"Empaque «{option.name}» {state}.")
    return redirect("giftwrap_panel:list")
