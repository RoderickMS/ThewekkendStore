"""
M20 — Dashboard administrativo básico (Etapa 4).

Versión "Must Have básico" acordada en la negociación: ventas simuladas por
periodo, pedidos por estado, productos más vendidos y productos con bajo
stock, sin gráficas avanzadas ni filtros complejos (solo un selector de
periodo).

Definiciones:
- **Venta**: pago con estado `exitoso` (PayPal Sandbox confirmó la captura).
  Se fecha por `paid_at`. Un pedido pagado y luego cancelado pasa a
  `reembolsado` y deja de contar.
- **Más vendidos**: unidades de artículos en pedidos pagados/en preparación/
  enviados/entregados creados dentro del periodo (usa la copia del nombre
  del pedido, así que no cambia si el producto se renombra).
"""
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Count, Sum
from django.db.models.functions import TruncDate, TruncMonth
from django.utils import timezone

from apps.inventory.services import low_stock_variants
from apps.payments.models import Payment

from .models import Order, OrderItem

PERIODS = [
    ("7", "últimos 7 días", 7),
    ("30", "últimos 30 días", 30),
    ("90", "últimos 90 días", 90),
    ("365", "últimos 12 meses", 365),
]
DEFAULT_PERIOD = "30"
MONTHS_ES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


@dataclass
class Period:
    key: str
    label: str
    days: int
    start: object  # datetime aware
    end: object

    @property
    def by_month(self) -> bool:
        return self.days > 90


def resolve_period(raw, now=None) -> Period:
    now = now or timezone.now()
    for key, label, days in PERIODS:
        if key == raw:
            break
    else:
        key, label, days = next(p for p in PERIODS if p[0] == DEFAULT_PERIOD)
    local_today = timezone.localtime(now).replace(hour=0, minute=0, second=0, microsecond=0)
    start = local_today - timedelta(days=days - 1)
    if days > 90:
        start = start.replace(day=1)
    return Period(key, label, days, start, now)


def _sales_queryset(period):
    return Payment.objects.filter(
        status=Payment.Status.SUCCESS, paid_at__gte=period.start, paid_at__lte=period.end
    )


def sales_summary(period) -> dict:
    data = _sales_queryset(period).aggregate(total=Sum("amount"), count=Count("pk"))
    total = data["total"] or Decimal("0")
    count = data["count"] or 0
    return {
        "total": total,
        "count": count,
        "average": (total / count).quantize(Decimal("0.01")) if count else Decimal("0"),
    }


def sales_series(period) -> list:
    """Ventas agrupadas por día (≤ 90 días) o por mes, incluyendo los
    periodos sin ventas, con el porcentaje relativo para dibujar barras."""
    tz = timezone.get_current_timezone()
    trunc = TruncMonth("paid_at", tzinfo=tz) if period.by_month else TruncDate("paid_at", tzinfo=tz)
    rows = (
        _sales_queryset(period)
        .annotate(bucket=trunc)
        .values("bucket")
        .annotate(total=Sum("amount"), count=Count("pk"))
        .order_by("bucket")
    )
    found = {}
    for row in rows:
        bucket = row["bucket"]
        if hasattr(bucket, "date"):
            bucket = bucket.date()
        key = (bucket.year, bucket.month) if period.by_month else bucket
        found[key] = (row["total"] or Decimal("0"), row["count"])

    start = timezone.localtime(period.start).date()
    end = timezone.localtime(period.end).date()
    series = []
    if period.by_month:
        year, month = start.year, start.month
        while (year, month) <= (end.year, end.month):
            total, count = found.get((year, month), (Decimal("0"), 0))
            series.append({"label": f"{MONTHS_ES[month - 1]} {str(year)[2:]}", "total": total, "count": count})
            month += 1
            if month > 12:
                year, month = year + 1, 1
    else:
        day = start
        while day <= end:
            total, count = found.get(day, (Decimal("0"), 0))
            series.append({"label": day.strftime("%d/%m"), "date": date(day.year, day.month, day.day), "total": total, "count": count})
            day += timedelta(days=1)

    peak = max((row["total"] for row in series), default=Decimal("0"))
    for row in series:
        row["pct"] = int(row["total"] * 100 / peak) if peak else 0
    return series


def orders_by_status(period=None) -> list:
    orders = Order.objects.all()
    if period is not None:
        orders = orders.filter(created_at__gte=period.start, created_at__lte=period.end)
    counts = dict(orders.values_list("status").annotate(n=Count("pk")))
    total = sum(counts.values())
    return [
        {
            "value": value,
            "label": label,
            "count": counts.get(value, 0),
            "pct": int(counts.get(value, 0) * 100 / total) if total else 0,
        }
        for value, label in Order.Status.choices
    ]


def top_products(period, limit=5) -> list:
    rows = (
        OrderItem.objects.filter(
            order__status__in=Order.SOLD_STATUSES,
            order__created_at__gte=period.start,
            order__created_at__lte=period.end,
        )
        .values("product_name")
        .annotate(units=Sum("quantity"), revenue=Sum("subtotal"), orders=Count("order", distinct=True))
        .order_by("-units", "-revenue", "product_name")[:limit]
    )
    rows = list(rows)
    peak = max((r["units"] for r in rows), default=0)
    for row in rows:
        row["pct"] = int(row["units"] * 100 / peak) if peak else 0
    return rows


def build_dashboard(raw_period, low_stock_limit=8) -> dict:
    period = resolve_period(raw_period)
    low_stock = low_stock_variants()
    return {
        "period": period,
        "periods": PERIODS,
        "sales": sales_summary(period),
        "series": sales_series(period),
        "by_status": orders_by_status(period),
        "by_status_all": orders_by_status(),
        "top_products": top_products(period),
        "low_stock": list(low_stock[:low_stock_limit]),
        "low_stock_count": low_stock.count(),
        "out_of_stock_count": low_stock.filter(stock_quantity=0).count(),
    }
