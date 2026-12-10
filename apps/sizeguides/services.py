from dataclasses import dataclass, field

from django.db.models import Prefetch

from .models import SizeGuide, SizeGuideEntry


@dataclass
class GuideTable:
    guide: SizeGuide
    columns: list = field(default_factory=list)  # [(medida, unidad)]
    rows: list = field(default_factory=list)  # [{"label", "cells", "highlight"}]


def guide_for_product(product):
    """Guía activa más específica para el producto: la de su categoría o, si
    no tiene, la del ancestro más cercano. Devuelve None si no hay."""
    entries = Prefetch("entries", queryset=SizeGuideEntry.objects.order_by("order", "id"))
    category, visited = product.category, set()
    while category is not None and category.pk not in visited:
        visited.add(category.pk)
        guide = (
            SizeGuide.objects.filter(category=category, is_active=True)
            .prefetch_related(entries)
            .first()
        )
        if guide and guide.entries.all():
            return guide
        category = category.parent
    return None


def build_table(guide, highlight=()) -> GuideTable:
    """Convierte las filas «talla × medida» en una tabla: una fila por talla
    y una columna por medida, en el orden en que se registraron.

    `highlight`: valores de variantes del producto (p. ej. «30 ml») para
    resaltar las tallas que se pueden comprar."""
    columns, labels, cells = [], [], {}
    for entry in guide.entries.all():
        column = (entry.dimension, entry.unit)
        if column not in columns:
            columns.append(column)
        if entry.size_label not in labels:
            labels.append(entry.size_label)
        cells[(entry.size_label, column)] = entry.value
    wanted = {str(v).strip().lower() for v in highlight if v}
    rows = [
        {
            "label": label,
            "cells": [cells.get((label, column)) for column in columns],
            "highlight": label.lower() in wanted,
        }
        for label in labels
    ]
    return GuideTable(guide=guide, columns=columns, rows=rows)


def table_for_product(product, variants=()):
    guide = guide_for_product(product)
    if guide is None:
        return None
    return build_table(guide, highlight=[v.attribute_value for v in variants])
