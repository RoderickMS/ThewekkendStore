"""C01 — cupones: reglas de vigencia, tipo, mínimo y usos; el total nunca
queda incoherente y siempre se calcula en servidor (T06)."""
from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.orders.models import Order
from apps.orders.services import OrderError, cancel_by_customer, create_order_from_cart
from apps.testing import FakePayPalMixin, fill_cart, make_address, make_paid_order, make_user, make_variant

from .models import Coupon
from .services import CouponError, compute_discount, validate_coupon


def make_coupon(code="FINDE10", **extra):
    data = dict(discount_type=Coupon.DiscountType.PERCENT, value=Decimal("10"))
    data.update(extra)
    return Coupon.objects.create(code=code, **data)


class CouponRulesTests(FakePayPalMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.ana = make_user("ana")
        self.variant = make_variant(stock=20, price="25.00")

    def test_percent_and_fixed_discounts(self):
        self.assertEqual(compute_discount(make_coupon(value=Decimal("15")), Decimal("33.33")), Decimal("5.00"))
        fixed = make_coupon("MENOS5", discount_type=Coupon.DiscountType.FIXED, value=Decimal("5"))
        self.assertEqual(validate_coupon("menos5 ", self.ana, Decimal("30")).discount, Decimal("5.00"))
        self.assertEqual(fixed.code, "MENOS5")

    def test_inactive_expired_future_and_unknown(self):
        now = timezone.now()
        make_coupon("OFF", is_active=False)
        make_coupon("OLD", valid_from=now - timedelta(days=10), valid_until=now - timedelta(days=1))
        make_coupon("SOON", valid_from=now + timedelta(days=1))
        for code, text in (("OFF", "no existe"), ("OLD", "venció"), ("SOON", "todavía no"), ("NADA", "no existe")):
            with self.subTest(code=code), self.assertRaisesMessage(CouponError, text):
                validate_coupon(code, self.ana, Decimal("50"))

    def test_minimum_purchase(self):
        make_coupon(min_order_total=Decimal("40"))
        with self.assertRaisesMessage(CouponError, "compra mínima"):
            validate_coupon("FINDE10", self.ana, Decimal("39.99"))

    def test_discount_can_never_cover_the_whole_total(self):
        make_coupon("GRANDE", discount_type=Coupon.DiscountType.FIXED, value=Decimal("100"))
        with self.assertRaisesMessage(CouponError, "supera el total"):
            validate_coupon("GRANDE", self.ana, Decimal("25"))

    def test_model_validation(self):
        with self.assertRaises(ValidationError):
            Coupon(code="X", discount_type=Coupon.DiscountType.PERCENT, value=Decimal("100")).full_clean()
        now = timezone.now()
        with self.assertRaises(ValidationError):
            Coupon(code="Y", value=Decimal("5"), valid_from=now, valid_until=now - timedelta(hours=1)).full_clean()

    def test_order_stores_coupon_and_server_side_total(self):
        make_coupon(value=Decimal("10"))
        order = create_order_from_cart(self.ana, fill_cart(self.ana, (self.variant, 2)), make_address(self.ana), coupon_code="finde10")
        self.assertEqual((order.subtotal, order.discount, order.total), (Decimal("50.00"), Decimal("5.00"), Decimal("45.00")))
        self.assertEqual(order.coupon_code, "FINDE10")
        # PayPal cobra el total con descuento
        from apps.payments.services import initiate_payment

        self.assertEqual(initiate_payment(order).amount, Decimal("45.00"))

    def test_per_user_limit_and_cancellation_frees_the_use(self):
        make_coupon(max_uses_per_user=1)
        make_paid_order(self.ana, (self.variant, 1), coupon_code="FINDE10")
        with self.assertRaisesMessage(CouponError, "Ya usaste"):
            validate_coupon("FINDE10", self.ana, Decimal("25"))
        with self.assertRaises(OrderError):
            create_order_from_cart(self.ana, fill_cart(self.ana, (self.variant, 1)), make_address(self.ana), coupon_code="FINDE10")

        luis = make_user("luis")
        pending = create_order_from_cart(luis, fill_cart(luis, (self.variant, 1)), make_address(luis), coupon_code="FINDE10")
        cancel_by_customer(pending, luis)
        self.assertEqual(validate_coupon("FINDE10", luis, Decimal("25")).discount, Decimal("2.50"))

    def test_new_checkout_reuses_coupon_of_replaced_pending_order(self):
        make_coupon(max_uses=1, max_uses_per_user=1)
        address = make_address(self.ana)
        cart = fill_cart(self.ana, (self.variant, 1))
        first = create_order_from_cart(self.ana, cart, address, coupon_code="FINDE10")
        validate_coupon("FINDE10", self.ana, Decimal("25"))  # vista previa: el pendiente propio no cuenta
        second = create_order_from_cart(self.ana, cart, address, coupon_code="FINDE10")
        first.refresh_from_db()
        self.assertEqual(first.status, Order.Status.CANCELLED)
        self.assertEqual(second.discount, Decimal("2.50"))

    def test_global_limit(self):
        make_coupon(max_uses=1, max_uses_per_user=0)
        make_paid_order(self.ana, (self.variant, 1), coupon_code="FINDE10")
        with self.assertRaisesMessage(CouponError, "límite de usos"):
            validate_coupon("FINDE10", make_user("luis"), Decimal("25"))


class CouponCartViewTests(FakePayPalMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.ana = make_user("ana")
        self.address = make_address(self.ana)
        self.variant = make_variant(stock=5, price="20.00")
        self.client.force_login(self.ana)
        self.client.post(reverse("carts:add"), {"variant_id": self.variant.pk, "quantity": 2})

    def test_apply_shows_discount_and_checkout_uses_it(self):
        make_coupon(value=Decimal("25"))
        response = self.client.post(reverse("carts:coupon_apply"), {"code": "finde10"}, follow=True)
        self.assertContains(response, "Cupón FINDE10 aplicado")
        self.assertEqual(response.context["total"], Decimal("30.00"))
        self.client.post(reverse("carts:checkout"), {"address_id": self.address.pk, "total": "0.01"})
        order = Order.objects.get()
        self.assertEqual(order.total, Decimal("30.00"))
        self.assertNotIn("coupon_code", self.client.session)

    def test_invalid_code_shows_clear_error(self):
        response = self.client.post(reverse("carts:coupon_apply"), {"code": "NOEXISTE"}, follow=True)
        self.assertContains(response, "no existe o no está activo")
        self.assertEqual(response.context["discount"], 0)

    def test_coupon_that_stops_being_valid_is_removed_from_cart(self):
        coupon = make_coupon()
        self.client.post(reverse("carts:coupon_apply"), {"code": "FINDE10"})
        coupon.is_active = False
        coupon.save()
        response = self.client.get(reverse("carts:detail"))
        self.assertContains(response, "Se quitó el cupón")
        self.assertNotIn("coupon_code", self.client.session)

    def test_remove_coupon(self):
        make_coupon()
        self.client.post(reverse("carts:coupon_apply"), {"code": "FINDE10"})
        self.client.post(reverse("carts:coupon_remove"))
        self.assertNotIn("coupon_code", self.client.session)
