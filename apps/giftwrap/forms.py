from django import forms

from apps.ui import TailwindFormMixin

from .models import MAX_PRICE, GiftWrapOption


class GiftWrapOptionForm(TailwindFormMixin, forms.ModelForm):
    class Meta:
        model = GiftWrapOption
        fields = ["name", "description", "price", "allows_message", "is_active", "order"]
        widgets = {
            "price": forms.NumberInput(attrs={"min": "0", "max": str(MAX_PRICE), "step": "0.01", "required": True}),
            "order": forms.NumberInput(attrs={"min": "0", "max": "999"}),
            "name": forms.TextInput(attrs={"required": True, "minlength": "3"}),
        }

    def clean_name(self):
        name = " ".join(self.cleaned_data["name"].split())
        if len(name) < 3:
            raise forms.ValidationError("El nombre debe tener al menos 3 caracteres.")
        duplicate = GiftWrapOption.objects.filter(name__iexact=name).exclude(pk=self.instance.pk)
        if duplicate.exists():
            raise forms.ValidationError("Ya existe un empaque con ese nombre.")
        return name
