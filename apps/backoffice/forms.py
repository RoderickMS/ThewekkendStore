"""
Formularios del panel administrativo propio (categorías, productos,
variantes, imágenes, inventario y cupones).

Regla clave (M04): el stock NUNCA se edita directamente. Una variante nueva
puede traer «stock inicial», que se registra como movimiento de entrada; lo
demás pasa por el formulario de movimientos, que llama a `register_movement`.
"""
from decimal import Decimal

from django import forms
from django.forms import BaseInlineFormSet, inlineformset_factory
from django.utils.text import slugify

from apps.catalog.models import Category, Product, ProductImage, ProductVariant
from apps.coupons.models import Coupon
from apps.inventory.models import StockMovement
from apps.ui import TailwindFormMixin

MAX_PRICE = Decimal("99999.99")
MAX_STOCK_MOVE = 100000


def _norm(text) -> str:
    return " ".join(str(text or "").split())


# --- Categorías -------------------------------------------------------------------


class CategoryForm(TailwindFormMixin, forms.ModelForm):
    class Meta:
        model = Category
        fields = ["name", "parent", "description", "image", "is_active", "order"]
        widgets = {
            "name": forms.TextInput(attrs={"required": True, "minlength": "2"}),
            "description": forms.Textarea(attrs={"rows": 3}),
            "order": forms.NumberInput(attrs={"min": "0", "max": "999"}),
            "image": forms.ClearableFileInput(attrs={"accept": "image/*"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        parents = Category.objects.select_related("parent").order_by("parent__name", "name")
        if self.instance.pk:
            # Una categoría no puede colgar de sí misma ni de sus descendientes.
            parents = parents.exclude(pk__in=self._descendant_ids(self.instance))
        self.fields["parent"].queryset = parents
        self.fields["parent"].empty_label = "— ninguna (categoría principal) —"

    @staticmethod
    def _descendant_ids(category):
        ids, frontier = {category.pk}, [category.pk]
        while frontier:
            frontier = list(Category.objects.filter(parent_id__in=frontier).values_list("pk", flat=True))
            ids.update(frontier)
        return ids

    def clean_name(self):
        name = _norm(self.cleaned_data["name"])
        if len(name) < 2:
            raise forms.ValidationError("El nombre debe tener al menos 2 caracteres.")
        slug = slugify(name)
        if not slug:
            raise forms.ValidationError("Usa letras o números en el nombre.")
        # El slug (URL pública) se genera al crear y luego no cambia, para no
        # romper enlaces. Al crear se valida que no choque con otra categoría.
        if not self.instance.pk:
            clash = Category.objects.filter(slug=slug).first()
            if clash:
                raise forms.ValidationError(f"Ya existe la categoría «{clash}» con un nombre equivalente.")
        return name


# --- Productos ----------------------------------------------------------------------


class ProductForm(TailwindFormMixin, forms.ModelForm):
    class Meta:
        model = Product
        fields = [
            "name",
            "category",
            "short_description",
            "description",
            "base_price",
            "low_stock_threshold",
            "is_active",
            "related_products",
        ]
        widgets = {
            "name": forms.TextInput(attrs={"required": True, "minlength": "2"}),
            "short_description": forms.TextInput(),
            "description": forms.Textarea(attrs={"rows": 4}),
            "base_price": forms.NumberInput(
                attrs={"min": "0.01", "max": str(MAX_PRICE), "step": "0.01", "required": True}
            ),
            "low_stock_threshold": forms.NumberInput(attrs={"min": "0", "max": "9999"}),
            "related_products": forms.SelectMultiple(attrs={"size": 6}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = Category.objects.select_related("parent").order_by("parent__name", "name")
        self.fields["category"].empty_label = "Elige una categoría"
        related = Product.objects.order_by("name")
        if self.instance.pk:
            related = related.exclude(pk=self.instance.pk)
        self.fields["related_products"].queryset = related
        self.fields["related_products"].help_text = (
            "Opcional (C02). Mantén Ctrl/Cmd para elegir varios. Si no eliges, se recomiendan "
            "productos de la misma categoría."
        )

    def clean_name(self):
        name = _norm(self.cleaned_data["name"])
        if len(name) < 2:
            raise forms.ValidationError("El nombre debe tener al menos 2 caracteres.")
        if not slugify(name):
            raise forms.ValidationError("Usa letras o números en el nombre.")
        return name

    def clean_base_price(self):
        price = self.cleaned_data["base_price"]
        if price is None or price <= 0:
            raise forms.ValidationError("El precio debe ser mayor que 0.")
        if price > MAX_PRICE:
            raise forms.ValidationError(f"El precio no puede superar ${MAX_PRICE}.")
        return price


class VariantForm(TailwindFormMixin, forms.ModelForm):
    initial_stock = forms.IntegerField(
        label="stock inicial",
        required=False,
        min_value=0,
        max_value=MAX_STOCK_MOVE,
        widget=forms.NumberInput(attrs={"min": "0", "max": str(MAX_STOCK_MOVE)}),
        help_text="Solo para variantes nuevas: se registra como movimiento de entrada.",
    )

    class Meta:
        model = ProductVariant
        fields = [
            "sku",
            "attribute_name",
            "attribute_value",
            "price_override",
            "is_active",
            "image",
            "description_override",
        ]
        widgets = {
            "sku": forms.TextInput(attrs={"placeholder": "Ej. GLZ-30"}),
            "attribute_name": forms.TextInput(attrs={"placeholder": "Presentación"}),
            "attribute_value": forms.TextInput(attrs={"placeholder": "Ej. 30 ml, M, Rojo"}),
            "price_override": forms.NumberInput(attrs={"min": "0.01", "max": str(MAX_PRICE), "step": "0.01"}),
            "description_override": forms.Textarea(attrs={"rows": 2}),
            "image": forms.ClearableFileInput(attrs={"accept": "image/*"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk is None:
            # Una fila nueva empieza vacía (sin «Presentación / Único» precargado):
            # así no choca con la variante que ya existe y, si no se toca, se ignora.
            # Si se deja vacía, al guardar se usa «Presentación: Único».
            self.initial["attribute_name"] = ""
            self.initial["attribute_value"] = ""

    def validate_unique(self):
        # La unicidad la valida el formset con mensajes claros: SKU en
        # clean_sku y «atributo + valor» en BaseVariantFormSet.clean.
        pass

    def clean_sku(self):
        sku = _norm(self.cleaned_data["sku"]).upper().replace(" ", "-")
        if not sku:
            raise forms.ValidationError("Indica el SKU.")
        if ProductVariant.objects.filter(sku__iexact=sku).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError(f"El SKU «{sku}» ya lo usa otra variante.")
        return sku

    def clean_attribute_name(self):
        return _norm(self.cleaned_data.get("attribute_name")) or "Presentación"

    def clean_attribute_value(self):
        return _norm(self.cleaned_data.get("attribute_value")) or "Único"

    def clean_price_override(self):
        price = self.cleaned_data.get("price_override")
        if price is not None and price <= 0:
            raise forms.ValidationError("Si defines un precio propio, debe ser mayor que 0.")
        return price

    def clean_initial_stock(self):
        value = self.cleaned_data.get("initial_stock") or 0
        if value and self.instance.pk:
            raise forms.ValidationError("Para cambiar el stock de una variante existente registra un movimiento.")
        return value


class BaseVariantFormSet(BaseInlineFormSet):
    def validate_unique(self):
        # Reemplazado por clean(): el mensaje genérico de Django mencionaba
        # nombres internos de campos (attribute_name, attribute_value).
        pass

    def clean(self):
        super().clean()
        if any(self.errors):
            return
        seen_sku, seen_attr, count = set(), set(), 0
        for form in self.forms:
            data = getattr(form, "cleaned_data", None)
            if not data or (form.instance.pk is None and not form.has_changed()):
                continue
            count += 1
            sku = data["sku"]
            attr = (data["attribute_name"].lower(), data["attribute_value"].lower())
            if sku in seen_sku:
                form.add_error("sku", "Este SKU está repetido en el formulario.")
            elif attr in seen_attr:
                form.add_error(
                    "attribute_value",
                    f"Ya hay otra variante con el mismo atributo y valor («{data['attribute_name']}: "
                    f"{data['attribute_value']}»). Escribe un valor distinto (p. ej. «60 ml») o deja "
                    "vacía esta fila si no quieres agregar otra variante.",
                )
            seen_sku.add(sku)
            seen_attr.add(attr)
        if count == 0:
            raise forms.ValidationError("Agrega al menos una variante (aunque sea «Presentación: Único»).")


VariantFormSet = inlineformset_factory(
    Product,
    ProductVariant,
    form=VariantForm,
    formset=BaseVariantFormSet,
    extra=1,
    can_delete=False,  # las variantes con pedidos no se borran: se desactivan (historial M14)
)


class ImageForm(TailwindFormMixin, forms.ModelForm):
    class Meta:
        model = ProductImage
        fields = ["image", "alt_text", "is_primary", "order"]
        widgets = {
            "image": forms.ClearableFileInput(attrs={"accept": "image/*"}),
            "order": forms.NumberInput(attrs={"min": "0", "max": "999"}),
        }


class BaseImageFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return
        primaries = [
            f
            for f in self.forms
            if getattr(f, "cleaned_data", None) and f.cleaned_data.get("is_primary") and not f.cleaned_data.get("DELETE")
        ]
        if len(primaries) > 1:
            raise forms.ValidationError("Marca solo una imagen como principal.")


ImageFormSet = inlineformset_factory(
    Product, ProductImage, form=ImageForm, formset=BaseImageFormSet, extra=1, can_delete=True, max_num=12
)


# --- Inventario ---------------------------------------------------------------------


class VariantChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        state = "" if obj.is_active and obj.product.is_active else " · inactiva"
        return f"{obj.product.name} — {obj.label} (SKU {obj.sku}, stock {obj.stock_quantity}){state}"


class MovementForm(TailwindFormMixin, forms.Form):
    """Movimientos manuales. Ventas y cancelaciones los registra el sistema."""

    TYPES = [
        (StockMovement.MovementType.ENTRADA, "Entrada (reposición)"),
        (StockMovement.MovementType.AJUSTE, "Ajuste (corrección, merma, conteo)"),
        (StockMovement.MovementType.DEVOLUCION, "Devolución de cliente"),
    ]

    variant = VariantChoiceField(
        queryset=ProductVariant.objects.select_related("product").order_by("product__name", "attribute_value"),
        label="variante",
        empty_label="Elige la variante",
        error_messages={"required": "Elige la variante.", "invalid_choice": "Esa variante no existe."},
    )
    movement_type = forms.ChoiceField(choices=TYPES, label="tipo de movimiento")
    quantity = forms.IntegerField(
        label="cantidad",
        min_value=-MAX_STOCK_MOVE,
        max_value=MAX_STOCK_MOVE,
        widget=forms.NumberInput(attrs={"required": True, "step": "1"}),
        help_text="Entrada y devolución: número positivo. Ajuste: positivo para sumar, negativo para restar.",
    )
    reason = forms.CharField(
        label="motivo",
        max_length=255,
        widget=forms.TextInput(attrs={"required": True, "minlength": "3", "placeholder": "Ej. Llegó pedido del proveedor"}),
    )

    def clean_reason(self):
        reason = _norm(self.cleaned_data["reason"])
        if len(reason) < 3:
            raise forms.ValidationError("Explica el motivo (al menos 3 caracteres).")
        return reason

    def clean(self):
        cleaned = super().clean()
        variant, kind, qty = cleaned.get("variant"), cleaned.get("movement_type"), cleaned.get("quantity")
        if qty is None or kind is None:
            return cleaned
        if qty == 0:
            self.add_error("quantity", "La cantidad no puede ser cero.")
        elif kind != StockMovement.MovementType.AJUSTE and qty < 0:
            self.add_error("quantity", "Las entradas y devoluciones suman stock: usa un número positivo.")
        elif variant is not None and variant.stock_quantity + qty < 0:
            self.add_error(
                "quantity", f"El stock no puede quedar negativo: hay {variant.stock_quantity} unidad(es)."
            )
        return cleaned


# --- Cupones --------------------------------------------------------------------------

DATETIME_FORMAT = "%Y-%m-%dT%H:%M"


class CouponForm(TailwindFormMixin, forms.ModelForm):
    class Meta:
        model = Coupon
        fields = [
            "code",
            "description",
            "discount_type",
            "value",
            "min_order_total",
            "valid_from",
            "valid_until",
            "max_uses",
            "max_uses_per_user",
            "is_active",
        ]
        widgets = {
            "code": forms.TextInput(attrs={"required": True, "minlength": "3", "style": "text-transform:uppercase"}),
            "value": forms.NumberInput(attrs={"min": "0.01", "step": "0.01", "required": True}),
            "min_order_total": forms.NumberInput(attrs={"min": "0", "step": "0.01"}),
            "valid_from": forms.DateTimeInput(attrs={"type": "datetime-local"}, format=DATETIME_FORMAT),
            "valid_until": forms.DateTimeInput(attrs={"type": "datetime-local"}, format=DATETIME_FORMAT),
            "max_uses": forms.NumberInput(attrs={"min": "1"}),
            "max_uses_per_user": forms.NumberInput(attrs={"min": "0"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("valid_from", "valid_until"):
            self.fields[name].input_formats = [DATETIME_FORMAT, "%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S"]

    def clean_code(self):
        code = "".join(self.cleaned_data["code"].split()).upper()
        if len(code) < 3:
            raise forms.ValidationError("El código debe tener al menos 3 caracteres.")
        if not all(ch.isalnum() or ch in "-_" for ch in code):
            raise forms.ValidationError("Usa solo letras, números, guion o guion bajo.")
        if Coupon.objects.filter(code__iexact=code).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Ya existe un cupón con ese código.")
        return code

    def clean_max_uses(self):
        value = self.cleaned_data.get("max_uses")
        if value is not None and value < 1:
            raise forms.ValidationError("Déjalo vacío para usos ilimitados o pon al menos 1.")
        return value
