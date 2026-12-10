"""
Etapa 5 — Módulo 1: tarifas de envío por zona.

El administrador registra zonas de entrega con su tarifa y si están activas.
En el checkout el cliente elige una zona activa; el costo se calcula y se
valida en el servidor y queda copiado en el pedido (`Order.shipping_cost`),
así que cambiar la tarifa después no altera los pedidos ya hechos.
"""
from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

MAX_RATE = Decimal("999.99")


class ShippingZone(models.Model):
    name = models.CharField(max_length=100, unique=True, verbose_name="nombre de la zona")
    description = models.CharField(
        max_length=200,
        blank=True,
        verbose_name="cobertura",
        help_text="Ej. provincias, ciudades o corregimientos que incluye.",
    )
    rate = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(MAX_RATE)],
        verbose_name="tarifa (USD)",
    )
    free_over = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.01"))],
        verbose_name="envío gratis desde (USD)",
        help_text="Opcional. Si el monto de productos llega a este valor, el envío no se cobra.",
    )
    estimated_days = models.CharField(
        max_length=50, blank=True, verbose_name="tiempo estimado", help_text="Ej. 1 a 2 días hábiles."
    )
    is_active = models.BooleanField(default=True, verbose_name="activa")
    order = models.PositiveIntegerField(default=0, verbose_name="orden")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "zona de envío"
        verbose_name_plural = "zonas de envío"
        ordering = ["order", "name"]
        constraints = [
            models.CheckConstraint(condition=models.Q(rate__gte=0), name="shipping_rate_not_negative"),
        ]

    def __str__(self):
        return self.name

    def cost_for(self, amount) -> Decimal:
        """Costo de envío para un monto de productos (ya con descuento)."""
        if self.free_over is not None and amount >= self.free_over:
            return Decimal("0.00")
        return self.rate
