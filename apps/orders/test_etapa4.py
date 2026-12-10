"""Pruebas de la Etapa 4 en pedidos: dashboard (M20), comprobante PDF (S02),
notificaciones por correo (S04) y manejo de errores (T09)."""
from datetime import timedelta
from decimal import Decimal
from unittest import mock

from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.orders.dashboard import build_dashboard, resolve_period, sales_series
from apps.orders.models import Order
from apps.orders.services import cancel_by_customer, change_status, create_order_from_cart
from apps.payments.models import Payment
from apps.testing import (
    FakePayPalMixin,
    fill_cart,
    make_address,
    make_paid_order,
    make_user,
    make_variant,
)


class DashboardTests(FakePayPalMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.admin = make_user("jefe", role="administrador")
        self.ana = make_user("ana")
        self.serum = make_variant(stock=10, price="20.00", name="Sérum", threshold=2)
        self.gloss = make_variant(stock=3, price="5.00", name="Gloss", threshold=5)
        make_paid_order(self.ana, (self.serum, 3), (self.gloss, 1))  # $65

    def test_sales_by_status_top_products_and_low_stock(self):
        data = build_dashboard("30")
        self.assertEqual(data["sales"]["total"], Decimal("65.00"))
        self.assertEqual(data["sales"]["count"], 1)
        self.assertEqual(data["top_products"][0]["product_name"], "Sérum")
        self.assertEqual(data["top_products"][0]["units"], 3)
        paid = next(r for r in data["by_status"] if r["value"] == "pagado")
        self.assertEqual(paid["count"], 1)
        # gloss: 3 - 1 = 2 <= umbral 5
        self.assertIn(self.gloss.pk, [v.pk for v in data["low_stock"]])
        self.assertEqual(sum(r["total"] for r in data["series"]), Decimal("65.00"))
        self.assertEqual(len(data["series"]), 30)
        self.assertEqual(max(r["pct"] for r in data["series"]), 100)

    def test_refunded_orders_do_not_count_as_sales(self):
        order = Order.objects.get()
        change_status(order, Order.Status.CANCELLED, user=self.admin)
        data = build_dashboard("30")
        self.assertEqual(data["sales"]["total"], Decimal("0"))
        self.assertEqual(data["top_products"], [])

    def test_sales_outside_period_are_excluded(self):
        Payment.objects.update(paid_at=timezone.now() - timedelta(days=40))
        self.assertEqual(build_dashboard("30")["sales"]["count"], 0)
        self.assertEqual(build_dashboard("90")["sales"]["count"], 1)

    def test_yearly_period_groups_by_month_and_invalid_period_falls_back(self):
        period = resolve_period("365")
        self.assertTrue(period.by_month)
        self.assertLessEqual(len(sales_series(period)), 13)
        self.assertEqual(resolve_period("abc").key, "30")

    def test_dashboard_page_for_admin_and_403_for_customers(self):
        self.client.force_login(self.admin)
        page = self.client.get(reverse("catalog:panel_home"), {"periodo": "7"})
        self.assertContains(page, "ventas por día")
        self.assertContains(page, "más vendidos")
        self.assertContains(page, "sérum")
        self.assertContains(page, "productos con bajo stock")
        self.client.force_login(self.ana)
        self.assertEqual(self.client.get(reverse("catalog:panel_home")).status_code, 403)


class ReceiptTests(FakePayPalMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.ana = make_user("ana", first_name="Ana")
        self.variant = make_variant(stock=5, price="12.50", name="Bálsamo")
        self.order = make_paid_order(self.ana, (self.variant, 2))

    def test_customer_downloads_pdf_of_paid_order(self):
        self.client.force_login(self.ana)
        response = self.client.get(reverse("orders:receipt", args=[self.order.number]), {"descargar": "1"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertTrue(response.content.startswith(b"%PDF"))
        self.assertIn("attachment", response["Content-Disposition"])
        detail = self.client.get(reverse("orders:detail", args=[self.order.number]))
        self.assertContains(detail, "comprobante pdf")

    def test_no_receipt_for_unpaid_orders(self):
        pending = create_order_from_cart(self.ana, fill_cart(self.ana, (self.variant, 1)), make_address(self.ana))
        self.client.force_login(self.ana)
        response = self.client.get(reverse("orders:receipt", args=[pending.number]), follow=True)
        self.assertContains(response, "El comprobante está disponible cuando el pago")
        self.assertNotEqual(response["Content-Type"], "application/pdf")

    def test_receipt_is_private_and_admin_can_see_it(self):
        self.client.force_login(make_user("intruso"))
        self.assertEqual(self.client.get(reverse("orders:receipt", args=[self.order.number])).status_code, 404)
        self.assertEqual(self.client.get(reverse("orders_panel:receipt", args=[self.order.number])).status_code, 403)
        self.client.force_login(make_user("jefe", role="administrador"))
        response = self.client.get(reverse("orders_panel:receipt", args=[self.order.number]))
        self.assertEqual(response["Content-Type"], "application/pdf")

    def test_pdf_error_shows_friendly_message(self):
        self.client.force_login(self.ana)
        with mock.patch("apps.orders.receipts.build_receipt_pdf", side_effect=RuntimeError("boom")):
            with self.assertLogs("apps.orders.views", level="ERROR"):
                response = self.client.get(reverse("orders:receipt", args=[self.order.number]), follow=True)
        self.assertContains(response, "No pudimos generar el comprobante")


class NotificationTests(FakePayPalMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.ana = make_user("ana")
        self.admin = make_user("jefe", role="administrador")
        self.variant = make_variant(stock=5, price="10.00", name="Crema")

    def _create(self):
        with self.captureOnCommitCallbacks(execute=True):
            return create_order_from_cart(self.ana, fill_cart(self.ana, (self.variant, 1)), make_address(self.ana))

    def test_order_created_paid_shipped_and_cancelled_emails(self):
        order = self._create()
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Recibimos tu pedido", mail.outbox[0].subject)
        self.assertEqual(mail.outbox[0].to, ["ana@example.com"])

        from apps.payments.services import initiate_payment, process_payment

        with self.captureOnCommitCallbacks(execute=True):
            process_payment(initiate_payment(order).reference, self.ana, "approve")
        self.assertIn("Pago confirmado", mail.outbox[-1].subject)
        self.assertIn(order.payment.reference, mail.outbox[-1].body)

        with self.captureOnCommitCallbacks(execute=True):
            change_status(order, Order.Status.PREPARING, user=self.admin)
            change_status(order, Order.Status.SHIPPED, user=self.admin, note="Guía 123")
        self.assertIn("va en camino", mail.outbox[-1].subject)
        self.assertIn("Guía 123", mail.outbox[-1].body)
        self.assertEqual(len(mail.outbox), 4)

    def test_customer_cancellation_email(self):
        order = self._create()
        with self.captureOnCommitCallbacks(execute=True):
            cancel_by_customer(order, self.ana)
        self.assertIn("fue cancelado", mail.outbox[-1].subject)

    @override_settings(ORDER_EMAIL_NOTIFICATIONS=False)
    def test_notifications_can_be_disabled(self):
        self._create()
        self.assertEqual(mail.outbox, [])

    def test_mail_failure_never_breaks_the_order(self):
        with mock.patch("django.core.mail.EmailMultiAlternatives.send", side_effect=OSError("smtp caído")):
            with self.assertLogs("apps.orders.notifications", level="ERROR"):
                order = self._create()
        self.assertEqual(Order.objects.get(pk=order.pk).status, Order.Status.PENDING_PAYMENT)


class ErrorPagesTests(TestCase):
    def test_custom_404(self):
        response = self.client.get("/esta-pagina-no-existe/")
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "no encontramos esta página", status_code=404)

    def test_unknown_product_and_order_give_404(self):
        self.assertEqual(self.client.get(reverse("catalog:product_detail", args=["nada"])).status_code, 404)
        self.client.force_login(make_user("ana"))
        self.assertEqual(self.client.get(reverse("orders:detail", args=["TWS-NOEXISTE"])).status_code, 404)

    def test_403_explains_reason(self):
        self.client.force_login(make_user("ana"))
        response = self.client.get(reverse("catalog:panel_home"))
        self.assertContains(response, "Se requieren permisos de administrador", status_code=403)

    def test_500_template_renders_without_context(self):
        from django.template.loader import render_to_string

        html = render_to_string("500.html")
        self.assertIn("algo salió mal", html)
