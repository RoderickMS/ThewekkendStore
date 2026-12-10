from django import forms
from django.forms import BaseInlineFormSet, inlineformset_factory

from apps.catalog.models import Category
from apps.ui import TailwindFormMixin

from .models import MAX_VALUE, SizeGuide, SizeGuideEntry


def _norm(text) -> str:
    return " ".join(str(text or "").split())


class SizeGuideForm(TailwindFormMixin, forms.ModelForm):
    class Meta:
        model = SizeGuide
        fields = ["name", "category", "description", "is_active"]
        widgets = {
            "name": forms.TextInput(attrs={"required": True, "minlength": "3"}),
            "category": forms.Select(attrs={"required": True}),
            "description": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = Category.objects.select_related("parent").order_by(
            "parent__name", "name"
        )
        self.fields["category"].empty_label = "Elige una categoría"

    def clean_name(self):
        name = _norm(self.cleaned_data["name"])
        if len(name) < 3:
            raise forms.ValidationError("El nombre debe tener al menos 3 caracteres.")
        return name

    def clean(self):
        cleaned = super().clean()
        category, active = cleaned.get("category"), cleaned.get("is_active")
        if category and active:
            other = SizeGuide.objects.filter(category=category, is_active=True).exclude(pk=self.instance.pk).first()
            if other:
                self.add_error(
                    "category",
                    f"La categoría «{category}» ya tiene la guía activa «{other.name}». "
                    "Desactívala primero o guarda esta como inactiva.",
                )
        return cleaned


class SizeGuideEntryForm(TailwindFormMixin, forms.ModelForm):
    class Meta:
        model = SizeGuideEntry
        fields = ["size_label", "dimension", "value", "unit", "order"]
        widgets = {
            "size_label": forms.TextInput(attrs={"placeholder": "Ej. M · 30 ml"}),
            "dimension": forms.TextInput(attrs={"placeholder": "Ej. Contenido"}),
            "value": forms.NumberInput(attrs={"min": "0.01", "max": str(MAX_VALUE), "step": "0.01"}),
            "order": forms.NumberInput(attrs={"min": "0", "max": "999"}),
        }

    def clean_size_label(self):
        value = _norm(self.cleaned_data["size_label"])
        if not value:
            raise forms.ValidationError("Indica la talla o presentación.")
        return value

    def clean_dimension(self):
        value = _norm(self.cleaned_data["dimension"])
        if not value:
            raise forms.ValidationError("Indica qué se mide.")
        return value[:1].upper() + value[1:]


class BaseEntryFormSet(BaseInlineFormSet):
    """Reglas entre filas: sin duplicados, una unidad por medida y al menos una fila."""

    def clean(self):
        super().clean()
        if any(self.errors):
            return
        seen, units, rows = set(), {}, 0
        for form in self.forms:
            if not hasattr(form, "cleaned_data") or not form.cleaned_data or form.cleaned_data.get("DELETE"):
                continue
            # Se copian antes de add_error(), que quita el campo de cleaned_data.
            size, dimension, unit = (form.cleaned_data[k] for k in ("size_label", "dimension", "unit"))
            rows += 1
            key = (size.lower(), dimension.lower())
            expected_unit = units.setdefault(dimension.lower(), unit)
            if key in seen:
                form.add_error("dimension", f"Ya registraste «{dimension}» para «{size}».")
            elif expected_unit != unit:
                form.add_error(
                    "unit", f"«{dimension}» ya usa {expected_unit}: usa la misma unidad en toda la columna."
                )
            seen.add(key)
        if rows == 0:
            raise forms.ValidationError("Agrega al menos una medida a la guía.")


EntryFormSet = inlineformset_factory(
    SizeGuide,
    SizeGuideEntry,
    form=SizeGuideEntryForm,
    formset=BaseEntryFormSet,
    extra=2,
    can_delete=True,
    max_num=200,
    validate_max=True,
)
