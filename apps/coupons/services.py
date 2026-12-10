"""
Reglas de cupones (C01). Todo se calcula en el servidor (T06):

- El cupón debe existir, estar activo y vigente.
- La compra debe alcanzar el mínimo configurado.
- No puede superar sus usos totales ni los usos por cliente. Cuentan como
  "uso" los pedidos que lo aplicaron y no están cancelados (un pedido que
  vence o se cancela libera el uso).
- El descuento se redondea a centavos y NUNCA puede igualar o superar el
  subtotal: el total pagable siempre es positivo y coherente.

`validate_coupon(..., lock=True)` bloquea la fila del cupón (SELECT ... FOR
UPDATE) para que dos pedidos simultáneos no consuman el último uso.
"""
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from django.utils import timezone

from .models import Coupon

CENT = Decimal("0.01")


class CouponError(Exception):
    """Cupón no aplicable; el mensaje se muestra al cliente."""


@dataclass
class CouponResult:
    coupon: Coupon
    discount: Decimal


def normalize_code(code) -> str:
    return (code or "").strip().upper()[:30]


def compute_discount(coupon, subtotal) -> Decimal:
    subtotal = Decimal(subtotal)
    if coupon.discount_type == Coupon.DiscountType.PERCENT:
        raw = subtotal * coupon.value / Decimal("100")
    else:
        raw = coupon.value
    return Decimal(raw).quantize(CENT, rounding=ROUND_HALF_UP)


def _active_uses(coupon, user=None, ignore_pending_of=None) -> int:
    """Pedidos no cancelados que usan el cupón. `ignore_pending_of` omite los
    pedidos pendientes de ese cliente: un nuevo checkout los reemplaza (se
    cancelan antes de validar el cupón en `create_order_from_cart`)."""
    from apps.orders.models import Order

    orders = Order.objects.filter(coupon=coupon).exclude(status=Order.Status.CANCELLED)
    if user is not None:
        orders = orders.filter(user=user)
    if ignore_pending_of is not None:
        orders = orders.exclude(user=ignore_pending_of, status=Order.Status.PENDING_PAYMENT)
    return orders.count()


def validate_coupon(code, user, subtotal, *, lock=False, now=None) -> CouponResult:
    code = normalize_code(code)
    if not code:
        raise CouponError("Escribe un código de cupón.")
    queryset = Coupon.objects.select_for_update() if lock else Coupon.objects.all()
    coupon = queryset.filter(code=code).first()
    if coupon is None or not coupon.is_active:
        raise CouponError(f"El cupón «{code}» no existe o no está activo.")

    now = now or timezone.now()
    if now < coupon.valid_from:
        raise CouponError(f"El cupón «{code}» todavía no está vigente.")
    if coupon.valid_until and now > coupon.valid_until:
        raise CouponError(f"El cupón «{code}» ya venció.")

    subtotal = Decimal(subtotal)
    if subtotal < coupon.min_order_total:
        raise CouponError(
            f"El cupón «{code}» requiere una compra mínima de ${coupon.min_order_total:.2f}."
        )
    authenticated = user is not None and getattr(user, "is_authenticated", False)
    own = user if authenticated else None
    if coupon.max_uses is not None and _active_uses(coupon, ignore_pending_of=own) >= coupon.max_uses:
        raise CouponError(f"El cupón «{code}» ya alcanzó su límite de usos.")
    if (
        authenticated
        and coupon.max_uses_per_user
        and _active_uses(coupon, user, ignore_pending_of=own) >= coupon.max_uses_per_user
    ):
        raise CouponError(f"Ya usaste el cupón «{code}» el máximo de veces permitido.")

    discount = compute_discount(coupon, subtotal)
    if discount >= subtotal:
        raise CouponError(
            f"El descuento de «{code}» supera el total de tu compra; agrega más productos para usarlo."
        )
    return CouponResult(coupon=coupon, discount=discount)
