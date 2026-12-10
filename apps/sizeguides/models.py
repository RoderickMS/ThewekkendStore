"""
Etapa 5 — Módulo 4: guías de tallas y medidas.

Una guía pertenece a una categoría y aplica a sus productos y a los de sus
subcategorías (si una subcategoría tiene guía propia, manda la más
específica). Cada guía tiene filas «talla o presentación × medida» con su
valor y unidad; en la ficha del producto se muestran como tabla.
"""
from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

MAX_VALUE = Decimal("99999.99")


class Unit(models.TextChoices):
    CM = "cm", "centímetros (cm)"
    MM = "mm", "milímetros (mm)"
    M = "m", "metros (m)"
    IN = "in", "pulgadas (in)"
    ML = "ml", "mililitros (ml)"
    L = "l", "litros (l)"
    FL_OZ = "fl oz", "onzas líquidas (fl oz)"
    G = "g", "gramos (g)"
    KG = "kg", "kilogramos (kg)"
    OZ = "oz", "onzas (oz)"


class SizeGuide(models.Model):
    name = models.CharField(max_length=120, verbose_name="nombre")
    category = models.ForeignKey(
        "catalog.Category", related_name="size_guides", on_delete=models.CASCADE, verbose_name="categoría"
    )
    description = models.TextField(
        blank=True, max_length=600, verbose_name="indicaciones", help_text="Ej. cómo medir o cómo elegir la presentación."
    )
    is_active = models.BooleanField(default=True, verbose_name="activa")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "guía de tallas"
        verbose_name_plural = "guías de tallas"
        ordering = ["category__name", "name"]
        constraints = [
            # Una categoría solo puede tener una guía activa a la vez.
            models.UniqueConstraint(
                fields=["category"],
                condition=models.Q(is_active=True),
                name="one_active_size_guide_per_category",
            )
        ]

    def __str__(self):
        return f"{self.name} ({self.category})"


class SizeGuideEntry(models.Model):
    guide = models.ForeignKey(SizeGuide, related_name="entries", on_delete=models.CASCADE, verbose_name="guía")
    size_label = models.CharField(
        max_length=40, verbose_name="talla o presentación", help_text="Ej. S, M, 30 ml, Mini."
    )
    dimension = models.CharField(max_length=60, verbose_name="medida", help_text="Ej. Contenido, Alto, Pecho.")
    value = models.DecimalField(
        max_digits=7,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01")), MaxValueValidator(MAX_VALUE)],
        verbose_name="valor",
    )
    unit = models.CharField(max_length=8, choices=Unit.choices, verbose_name="unidad")
    order = models.PositiveIntegerField(default=0, verbose_name="orden")

    class Meta:
        verbose_name = "medida"
        verbose_name_plural = "medidas"
        ordering = ["order", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["guide", "size_label", "dimension"], name="unique_size_dimension_per_guide"
            ),
            models.CheckConstraint(condition=models.Q(value__gt=0), name="size_value_positive"),
        ]

    def __str__(self):
        return f"{self.size_label} · {self.dimension}: {self.value} {self.unit}"
