"""Fábricas mínimas para las pruebas de las etapas 2 y 3."""
from decimal import Decimal
from itertools import count

from apps.accounts.models import Address, User
from apps.carts.models import Cart, CartItem
from apps.catalog.models import Category, Product, ProductVariant

_seq = count(1)


def make_user(username=None, role=User.Role.CLIENTE, **extra):
    username = username or f"user{next(_seq)}"
    return User.objects.create_user(
        username=username, password="pass12345!", email=f"{username}@example.com", role=role, **extra
    )


def make_address(user, **extra):
    data = dict(full_name="Ana Pérez", line1="Calle 50", city="Panamá", country="Panamá")
    data.update(extra)
    return Address.objects.create(user=user, **data)


def make_category(name, parent=None, **extra):
    return Category.objects.create(name=name, parent=parent, **extra)


def make_variant(stock=5, price="10.00", category=None, name=None, threshold=1, **extra):
    n = next(_seq)
    category = category or make_category(f"Categoría {n}")
    product = Product.objects.create(
        category=category,
        name=name or f"Producto {n}",
        base_price=Decimal(price),
        low_stock_threshold=threshold,
    )
    return ProductVariant.objects.create(
        product=product, sku=f"SKU-{n}", stock_quantity=stock, **extra
    )


def fill_cart(user, *pairs):
    """pairs: (variant, qty)."""
    cart, _ = Cart.objects.get_or_create(user=user)
    for variant, qty in pairs:
        CartItem.objects.update_or_create(cart=cart, variant=variant, defaults={"quantity": qty})
    return cart


# --- PayPal Sandbox falso para pruebas (T08) ----------------------------------
#
# Las pruebas nunca contactan a PayPal: se sustituye la pasarela por un doble
# con la misma interfaz (`create_order`, `approval_url`, `capture`). El flujo
# de negocio (`apps.payments.services`) es el real.

import uuid  # noqa: E402
from unittest import mock  # noqa: E402

from apps.payments.gateways import GatewayResult  # noqa: E402


class FakePayPal:
    name = "paypal_sandbox"
    # Resultado de la próxima captura: COMPLETED | DECLINED | CANCELLED.
    next_status = "COMPLETED"

    def create_order(self, order):
        return f"FAKE-{uuid.uuid4().hex[:12].upper()}"

    def approval_url(self, reference):
        return f"https://www.sandbox.paypal.com/checkoutnow?token={reference}"

    def capture(self, reference, amount, action):
        if FakePayPal.next_status == "COMPLETED":
            return GatewayResult("COMPLETED", "Pago confirmado (prueba).", f"CAP-{reference}")
        return GatewayResult(FakePayPal.next_status, "Operación no completada (prueba).")


class FakePayPalMixin:
    """Mezcla para `TestCase`: activa `FakePayPal` en servicios y vistas.

    Las subclases que definen `setUp` deben llamar primero a `super().setUp()`.
    """

    def setUp(self):
        FakePayPal.next_status = "COMPLETED"
        patches = [
            mock.patch("apps.payments.services.get_gateway", lambda provider=None: FakePayPal()),
            mock.patch("apps.payments.views.PayPalSandbox", FakePayPal),
            mock.patch("apps.carts.views.PayPalSandbox", FakePayPal),
        ]
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)
        super().setUp()


def make_paid_order(user, *pairs, address=None, coupon_code=None):
    """Pedido pagado por el flujo real (requiere `FakePayPalMixin` activo)."""
    from apps.orders.services import create_order_from_cart
    from apps.payments.services import initiate_payment, process_payment

    cart = fill_cart(user, *pairs)
    order = create_order_from_cart(user, cart, address or make_address(user), coupon_code=coupon_code)
    process_payment(initiate_payment(order).reference, user, "approve")
    order.refresh_from_db()
    return order


def deliver(order, admin):
    from apps.orders.services import change_status

    for status in ("en_preparacion", "enviado", "entregado"):
        change_status(order, status, user=admin)
    order.refresh_from_db()
    return order
