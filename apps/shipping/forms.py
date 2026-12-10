from decimal import Decimal

from django import forms

from apps.ui import TailwindFormMixin

from .models import MAX_RATE, ShippingZone


class ShippingZoneForm(TailwindFormMixin, forms.ModelForm):
    class Meta:
        model = ShippingZone
        fields = ["name", "description", "rate", "free_over", "estimated_days", "is_active", "order"]
        widgets = {
            "rate": forms.NumberInput(attrs={"min": "0", "max": str(MAX_RATE), "step": "0.01", "required": True}),
            "free_over": forms.NumberInput(attrs={"min": "0.01", "step": "0.01"}),
            "order": forms.NumberInput(attrs={"min": "0", "max": "999"}),
            "name": forms.TextInput(attrs={"required": True, "minlength": "3"}),
        }

    def clean_name(self):
        name = " ".join(self.cleaned_data["name"].split())
        if len(name) < 3:
            raise forms.ValidationError("El nombre debe tener al menos 3 caracteres.")
        duplicate = ShippingZone.objects.filter(name__iexact=name).exclude(pk=self.instance.pk)
        if duplicate.exists():
            raise forms.ValidationError("Ya existe una zona con ese nombre.")
        return name

    def clean(self):
        cleaned = super().clean()
        rate, free_over = cleaned.get("rate"), cleaned.get("free_over")
        if free_over is not None and rate == Decimal("0"):
            self.add_error("free_over", "La zona ya es gratuita: deja vacío «envío gratis desde».")
        return cleaned
