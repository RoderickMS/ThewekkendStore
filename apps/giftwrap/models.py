"""
Etapa 5 — Módulo 2: empaque y personalización de regalos.

El administrador configura las opciones de empaque y su costo. En el
checkout el cliente puede elegir una opción y escribir un mensaje; el costo
se valida en servidor, se suma al total y queda copiado en el pedido
(`Order.gift_wrap_name`, `gift_wrap_cost`, `gift_message`).
"""
from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

MAX_PRICE = Decimal("999.99")
MESSAGE_MAX_LENGTH = 200


class GiftWrapOption(models.Model):
    name = models.CharField(max_length=100, unique=True, verbose_name="nombre")
    description = models.CharField(
        max_length=200, blank=True, verbose_name="descripción", help_text="Ej. caja kraft con lazo de satín."
    )
    price = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(MAX_PRICE)],
        verbose_name="costo (USD)",
    )
    allows_message = models.BooleanField(
        default=True,
        verbose_name="admite mensaje",
        help_text="Si está marcado, el cliente puede agregar una tarjeta con mensaje personalizado.",
    )
    is_active = models.BooleanField(default=True, verbose_name="activo")
    order = models.PositiveIntegerField(default=0, verbose_name="orden")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "opción de empaque"
        verbose_name_plural = "opciones de empaque"
        ordering = ["order", "price", "name"]
        constraints = [
            models.CheckConstraint(condition=models.Q(price__gte=0), name="giftwrap_price_not_negative"),
        ]

    def __str__(self):
        return self.name
