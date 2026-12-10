"""
Etapa 5 — utilidades de interfaz para formularios con Tailwind CSS.

Tailwind se carga con el prefijo `tw-` (ver `templates/base/base.html`) para
convivir con la hoja de estilos original sin pisar sus clases.

`TailwindFormMixin` da estilo a los campos y deja en el HTML la validación
del navegador (required, min, max, maxlength). Es solo una ayuda: la
validación que cuenta siempre se repite en el servidor (forms y services).
"""
from django import forms

INPUT_CLASSES = (
    "tw-block tw-w-full tw-rounded-lg tw-border tw-border-solid tw-border-ink/25 tw-bg-white "
    "tw-px-3 tw-py-2 tw-text-sm tw-text-ink tw-shadow-sm focus:tw-border-ink "
    "focus:tw-outline-none focus:tw-ring-2 focus:tw-ring-ink/15"
)
CHECKBOX_CLASSES = "tw-h-4 tw-w-4 tw-accent-cocoa"
ERROR_CLASSES = " tw-border-red-500 tw-ring-2 tw-ring-red-200"


class TailwindFormMixin:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            widget = field.widget
            if isinstance(widget, (forms.CheckboxInput, forms.RadioSelect, forms.CheckboxSelectMultiple)):
                widget.attrs.setdefault("class", CHECKBOX_CLASSES)
                continue
            if isinstance(widget, forms.HiddenInput):
                continue
            widget.attrs["class"] = INPUT_CLASSES
            max_length = getattr(field, "max_length", None)
            if max_length:
                widget.attrs.setdefault("maxlength", max_length)

    def full_clean(self):
        # Se marca después de validar (no en __init__): los formsets agregan
        # campos como DELETE tras construir el formulario.
        super().full_clean()
        for name in self.errors:
            field = self.fields.get(name)
            if field is not None and "class" in field.widget.attrs and ERROR_CLASSES not in field.widget.attrs["class"]:
                field.widget.attrs["class"] += ERROR_CLASSES
                field.widget.attrs["aria-invalid"] = "true"
