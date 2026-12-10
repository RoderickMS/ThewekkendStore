"""Panel de guías de tallas y medidas (solo administradores, T05)."""
from django.contrib import messages
from django.db import IntegrityError, transaction
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.permissions import admin_required

from .forms import EntryFormSet, SizeGuideForm
from .models import SizeGuide
from .services import build_table


@admin_required
def guide_list(request):
    guides = (
        SizeGuide.objects.select_related("category", "category__parent")
        .prefetch_related("entries")
        .annotate(entry_count=Count("entries"))
    )
    for guide in guides:
        guide.table = build_table(guide)
    return render(request, "sizeguides/panel_list.html", {"guides": guides, "panel_section": "sizeguides"})


@admin_required
def guide_form(request, pk=None):
    guide = get_object_or_404(SizeGuide, pk=pk) if pk else SizeGuide()
    form = SizeGuideForm(request.POST or None, instance=guide)
    formset = EntryFormSet(request.POST or None, instance=guide, prefix="medidas")
    if request.method == "POST":
        if form.is_valid() and formset.is_valid():
            try:
                with transaction.atomic():
                    saved = form.save()
                    formset.instance = saved
                    formset.save()
            except IntegrityError:
                # Dos administradores activando guías de la misma categoría a la vez.
                form.add_error("category", "Esta categoría ya tiene una guía activa.")
            else:
                messages.success(request, f"Guía «{saved.name}» guardada.")
                return redirect("sizeguides_panel:list")
        messages.error(request, "Revisa los campos marcados en rojo.")
    return render(
        request,
        "sizeguides/panel_form.html",
        {"form": form, "formset": formset, "guide": guide if pk else None, "panel_section": "sizeguides"},
    )


@admin_required
@require_POST
def guide_toggle(request, pk):
    guide = get_object_or_404(SizeGuide.objects.select_related("category"), pk=pk)
    if not guide.is_active:
        other = SizeGuide.objects.filter(category=guide.category, is_active=True).exclude(pk=guide.pk).first()
        if other:
            messages.error(
                request, f"«{guide.category}» ya tiene la guía activa «{other.name}». Desactívala primero."
            )
            return redirect("sizeguides_panel:list")
        if not guide.entries.exists():
            messages.error(request, "Agrega al menos una medida antes de activar la guía.")
            return redirect("sizeguides_panel:list")
    guide.is_active = not guide.is_active
    guide.save(update_fields=["is_active", "updated_at"])
    state = "activada" if guide.is_active else "desactivada: ya no se muestra en la tienda"
    messages.success(request, f"Guía «{guide.name}» {state}.")
    return redirect("sizeguides_panel:list")
