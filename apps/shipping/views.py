"""Panel de zonas de envío (solo administradores, T05)."""
from django.contrib import messages
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.accounts.permissions import admin_required

from .forms import ShippingZoneForm
from .models import ShippingZone


@admin_required
def zone_list(request):
    zones = ShippingZone.objects.annotate(order_count=Count("orders")).order_by("order", "name")
    return render(request, "shipping/panel_zone_list.html", {"zones": zones, "panel_section": "shipping"})


@admin_required
def zone_form(request, pk=None):
    zone = get_object_or_404(ShippingZone, pk=pk) if pk else None
    form = ShippingZoneForm(request.POST or None, instance=zone)
    if request.method == "POST":
        if form.is_valid():
            saved = form.save()
            messages.success(request, f"Zona «{saved.name}» guardada.")
            return redirect("shipping_panel:list")
        messages.error(request, "Revisa los campos marcados.")
    return render(
        request,
        "panel/form_page.html",
        {
            "form": form,
            "title": f"editar zona: {zone.name}" if zone else "nueva zona de envío",
            "intro": "La tarifa se cobra en el checkout cuando el cliente elige esta zona. "
            "Los pedidos ya creados conservan el costo que se les aplicó.",
            "back_url": reverse("shipping_panel:list"),
            "panel_section": "shipping",
        },
    )


@admin_required
@require_POST
def zone_toggle(request, pk):
    zone = get_object_or_404(ShippingZone, pk=pk)
    zone.is_active = not zone.is_active
    zone.save(update_fields=["is_active", "updated_at"])
    state = "activada" if zone.is_active else "desactivada: ya no se ofrece en el checkout"
    messages.success(request, f"Zona «{zone.name}» {state}.")
    return redirect("shipping_panel:list")
