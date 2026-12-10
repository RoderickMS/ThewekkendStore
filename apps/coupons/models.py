"""
C01 — Cupones o descuentos (Etapa 4).

Un cupón tiene código, tipo de descuento (porcentaje o monto fijo), vigencia
y límites de uso. Las reglas se validan SIEMPRE en el servidor
(`apps.coupons.services`), con la fila del cupón bloqueada al crear el
pedido, para que el total nunca quede incoherente (T06).
"""
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone


class Coupon(models.Model):
    class DiscountType(models.TextChoices):
        PERCENT = "porcentaje", "Porcentaje"
        FIXED = "monto", "Monto fijo (USD)"

    code = models.CharField(
        max_length=30,
        unique=True,
        verbose_name="código",
        help_text="Se guarda en mayúsculas. Ej. FINDE10.",
    )
    description = models.CharField(max_length=255, blank=True, verbose_name="descripción")
    discount_type = models.CharField(
        max_length=20, choices=DiscountType.choices, default=DiscountType.PERCENT, verbose_name="tipo"
    )
    value = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
        verbose_name="valor",
        help_text="Porcentaje (1-99) o monto en USD según el tipo.",
    )
    min_order_total = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0"),
        validators=[MinValueValidator(Decimal("0"))],
        verbose_name="compra mínima",
    )
    valid_from = models.DateTimeField(default=timezone.now, verbose_name="válido desde")
    valid_until = models.DateTimeField(null=True, blank=True, verbose_name="válido hasta")
    max_uses = models.PositiveIntegerField(
        null=True, blank=True, verbose_name="usos totales", help_text="Vacío = ilimitado."
    )
    max_uses_per_user = models.PositiveIntegerField(
        default=1, verbose_name="usos por cliente", help_text="0 = ilimitado."
    )
    is_active = models.BooleanField(default=True, verbose_name="activo")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "cupón"
        verbose_name_plural = "cupones"
        ordering = ["-created_at"]

    def __str__(self):
        return self.code

    def clean(self):
        errors = {}
        if self.discount_type == self.DiscountType.PERCENT and self.value is not None:
            if not (Decimal("0") < self.value < Decimal("100")):
                errors["value"] = "Un descuento porcentual debe estar entre 1 y 99."
        if self.valid_until and self.valid_from and self.valid_until <= self.valid_from:
            errors["valid_until"] = "La fecha final debe ser posterior a la inicial."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.code = (self.code or "").strip().upper()
        super().save(*args, **kwargs)

    @property
    def label(self) -> str:
        if self.discount_type == self.DiscountType.PERCENT:
            return f"{self.value.normalize():f}% de descuento"
        return f"${self.value:.2f} de descuento"
