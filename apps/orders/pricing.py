"""
Etapa 5 — cálculo del total del pedido en un solo lugar.

total = (subtotal − descuento) + envío + empaque

- El descuento del cupón (C01) solo aplica a los productos.
- El envío gratis por monto («envío gratis desde») se mide sobre los
  productos ya con descuento.
Lo usan el checkout (para mostrar el resumen) y `create_order_from_cart`
(para guardar el pedido), así que ambos siempre coinciden.
"""
from dataclasses import dataclass
from decimal import Decimal

ZERO = Decimal("0.00")


@dataclass(frozen=True)
class OrderTotals:
    subtotal: Decimal
    discount: Decimal
    merchandise: Decimal
    shipping: Decimal
    gift_wrap: Decimal
    total: Decimal


def order_totals(subtotal, discount=ZERO, zone=None, wrap=None) -> OrderTotals:
    subtotal = Decimal(subtotal)
    discount = Decimal(discount or 0)
    merchandise = subtotal - discount
    shipping = zone.cost_for(merchandise) if zone is not None else ZERO
    gift = wrap.price if wrap is not None else ZERO
    return OrderTotals(subtotal, discount, merchandise, shipping, gift, merchandise + shipping + gift)
