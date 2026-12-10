"""Etapa 5: envío por zona y empaque de regalo dentro del pedido (checkout, total, panel, PDF)."""
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import User
from apps.coupons.models import Coupon
from apps.giftwrap.models import GiftWrapOption
from apps.orders.models import Order
from apps.orders.pricing import order_totals
from apps.orders.receipts import build_receipt_pdf
from apps.orders.services import OrderError, create_order_from_cart
from apps.payments.services import initiate_payment, process_payment
from apps.shipping.models import ShippingZone
from apps.testing import FakePayPalMixin, fill_cart, make_address, make_user, make_variant


class PricingTests(TestCase):
    def test_total_adds_shipping_and_gift_after_discount(self):
        zone = ShippingZone(name="Ciudad", rate=Decimal("3.50"))
        wrap = GiftWrapOption(name="Caja", price=Decimal("5.00"))
        totals = order_totals(Decimal("40.00"), Decimal("4.00"), zone, wrap)
        self.assertEqual(totals.merchandise, Decimal("36.00"))
        self.assertEqual(totals.shipping, Decimal("3.50"))
        self.assertEqual(totals.total, Decimal("44.50"))

    def test_free_shipping_threshold_uses_discounted_amount(self):
        zone = ShippingZone(name="Ciudad", rate=Decimal("3.50"), free_over=Decimal("45.00"))
        self.assertEqual(order_totals(Decimal("50.00"), Decimal("0"), zone).shipping, Decimal("0.00"))
        # Con el cupón los productos quedan en $40: ya no llega al envío gratis.
        self.assertEqual(order_totals(Decimal("50.00"), Decimal("10.00"), zone).shipping, Decimal("3.50"))


class OrderWithShippingAndGiftTests(FakePayPalMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.user = make_user("ana")
        self.address = make_address(self.user)
        self.variant = make_variant(stock=10, price="20.00")
        self.zone = ShippingZone.objects.create(name="Ciudad de Panamá", rate=Decimal("3.50"), free_over=Decimal("100"))
        self.interior = ShippingZone.objects.create(name="Interior", rate=Decimal("7.25"))
        self.wrap = GiftWrapOption.objects.create(name="Caja premium", price=Decimal("6.00"))

    def _order(self, **kwargs):
        cart = fill_cart(self.user, (self.variant, 2))
        return create_order_from_cart(self.user, cart, self.address, **kwargs)

    def test_order_keeps_copy_of_zone_wrap_and_message(self):
        order = self._order(shipping_zone_id=self.interior.pk, gift_wrap_id=self.wrap.pk, gift_message="  ¡Feliz   día!  ")
        self.assertEqual(order.shipping_zone_name, "Interior")
        self.assertEqual(order.shipping_cost, Decimal("7.25"))
        self.assertEqual(order.gift_wrap_name, "Caja premium")
        self.assertEqual(order.gift_wrap_cost, Decimal("6.00"))
        self.assertEqual(order.gift_message, "¡Feliz día!")
        self.assertEqual(order.total, Decimal("53.25"))  # 40 + 7.25 + 6

        # Cambiar tarifas después no altera el pedido.
        ShippingZone.objects.filter(pk=self.interior.pk).update(rate=Decimal("99"), name="Otra")
        GiftWrapOption.objects.filter(pk=self.wrap.pk).update(price=Decimal("50"))
        order.refresh_from_db()
        self.assertEqual((order.shipping_cost, order.shipping_zone_name, order.total), (Decimal("7.25"), "Interior", Decimal("53.25")))

    def test_zone_is_required_when_zones_exist(self):
        with self.assertRaisesMessage(OrderError, "Selecciona una zona de envío"):
            self._order()
        self.assertFalse(Order.objects.exists())

    def test_inactive_zone_or_wrap_is_rejected_in_server(self):
        ShippingZone.objects.filter(pk=self.zone.pk).update(is_active=False)
        with self.assertRaisesMessage(OrderError, "ya no está disponible"):
            self._order(shipping_zone_id=self.zone.pk)
        GiftWrapOption.objects.filter(pk=self.wrap.pk).update(is_active=False)
        with self.assertRaisesMessage(OrderError, "empaque elegido ya no está disponible"):
            self._order(shipping_zone_id=self.interior.pk, gift_wrap_id=self.wrap.pk)
        with self.assertRaisesMessage(OrderError, "ya no está disponible"):
            self._order(shipping_zone_id="abc")

    def test_message_rules(self):
        with self.assertRaisesMessage(OrderError, "elige primero un empaque"):
            self._order(shipping_zone_id=self.zone.pk, gift_message="Hola")
        with self.assertRaisesMessage(OrderError, "máximo 200"):
            self._order(shipping_zone_id=self.zone.pk, gift_wrap_id=self.wrap.pk, gift_message="x" * 201)
        bag = GiftWrapOption.objects.create(name="Bolsa", price=Decimal("1.00"), allows_message=False)
        with self.assertRaisesMessage(OrderError, "no incluye tarjeta"):
            self._order(shipping_zone_id=self.zone.pk, gift_wrap_id=bag.pk, gift_message="Hola")

    def test_coupon_and_free_shipping_together(self):
        Coupon.objects.create(code="DIEZ", discount_type="monto", value=Decimal("10"), max_uses_per_user=0)
        cart = fill_cart(self.user, (self.variant, 6))  # $120
        order = create_order_from_cart(self.user, cart, self.address, coupon_code="DIEZ", shipping_zone_id=self.zone.pk)
        self.assertEqual(order.shipping_cost, Decimal("0.00"))  # 110 >= 100
        self.assertEqual(order.total, Decimal("110.00"))

    def test_payment_amount_includes_shipping_and_gift(self):
        order = self._order(shipping_zone_id=self.interior.pk, gift_wrap_id=self.wrap.pk)
        payment = initiate_payment(order)
        self.assertEqual(payment.amount, Decimal("53.25"))
        process_payment(payment.reference, self.user, "approve")
        order.refresh_from_db()
        pdf = build_receipt_pdf(order)
        self.assertTrue(pdf.startswith(b"%PDF"))

    def test_confirmation_email_lists_shipping_and_gift(self):
        from django.core import mail

        with self.captureOnCommitCallbacks(execute=True):
            self._order(shipping_zone_id=self.interior.pk, gift_wrap_id=self.wrap.pk)
        body = mail.outbox[-1].body
        self.assertIn("Envío (Interior): $7,25", body)
        self.assertIn("Empaque de regalo (Caja premium): $6,00", body)
        self.assertIn("Total: $53,25", body)

    def test_no_zones_configured_keeps_previous_behaviour(self):
        ShippingZone.objects.all().delete()
        order = self._order()
        self.assertEqual((order.shipping_cost, order.shipping_zone_name, order.total), (Decimal("0"), "", Decimal("40.00")))


class CheckoutViewTests(FakePayPalMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.user = make_user("bea")
        self.address = make_address(self.user)
        self.variant = make_variant(stock=10, price="15.00")
        self.zone = ShippingZone.objects.create(name="Ciudad", rate=Decimal("3.50"), estimated_days="1 día")
        ShippingZone.objects.create(name="Vieja", rate=Decimal("1.00"), is_active=False)
        self.wrap = GiftWrapOption.objects.create(name="Caja", price=Decimal("4.00"))
        self.client.force_login(self.user)
        self.client.post(reverse("carts:add"), {"variant_id": self.variant.pk, "quantity": 2})

    def test_checkout_shows_active_zones_wraps_and_total_before_paying(self):
        page = self.client.get(reverse("carts:checkout"))
        self.assertContains(page, "zona de envío")
        self.assertContains(page, "Ciudad")
        self.assertNotContains(page, "Vieja")
        self.assertContains(page, "Caja")
        self.assertContains(page, "$33,50")  # 30 + 3.50 (primera zona preseleccionada)

    def test_post_creates_order_with_options_and_redirects_to_paypal(self):
        response = self.client.post(
            reverse("carts:checkout"),
            {"address_id": self.address.pk, "shipping_zone": self.zone.pk, "gift_wrap": self.wrap.pk, "gift_message": "Para ti", "total": "1.00"},
        )
        order = Order.objects.get()
        self.assertEqual(response.status_code, 302)
        self.assertEqual(order.total, Decimal("37.50"))  # el "total" del navegador se ignora
        self.assertEqual(order.gift_message, "Para ti")
        detail = self.client.get(reverse("orders:detail", args=[order.number]))
        self.assertContains(detail, "Para ti")
        self.assertContains(detail, "envío (ciudad)")

    def test_invalid_options_show_errors_and_create_nothing(self):
        response = self.client.post(
            reverse("carts:checkout"), {"address_id": self.address.pk, "shipping_zone": "", "gift_message": "Hola"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Selecciona una zona de envío")
        self.assertContains(response, "elige primero un empaque")
        self.assertFalse(Order.objects.exists())

    def test_admin_sees_gift_selection_in_panel(self):
        self.client.post(
            reverse("carts:checkout"),
            {"address_id": self.address.pk, "shipping_zone": self.zone.pk, "gift_wrap": self.wrap.pk, "gift_message": "Sorpresa"},
        )
        order = Order.objects.get()
        self.client.force_login(make_user("jefa", role=User.Role.ADMIN))
        self.assertContains(self.client.get(reverse("orders_panel:list")), "regalo")
        detail = self.client.get(reverse("orders_panel:detail", args=[order.number]))
        self.assertContains(detail, "Caja")
        self.assertContains(detail, "Sorpresa")
        self.assertContains(detail, "zona: <b>Ciudad</b>")
