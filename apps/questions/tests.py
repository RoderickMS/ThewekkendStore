from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import User
from apps.testing import make_user, make_variant

from .models import ProductQuestion
from .services import MAX_PENDING_PER_PRODUCT


class QuestionFlowTests(TestCase):
    def setUp(self):
        self.product = make_variant().product
        self.customer = make_user("carla")
        self.admin = make_user("admin1", role=User.Role.ADMIN)
        self.ask_url = reverse("questions:ask", args=[self.product.slug])
        self.detail_url = self.product.get_absolute_url()

    def test_guest_is_sent_to_login_and_admin_cannot_ask(self):
        response = self.client.post(self.ask_url, {"question": "¿Sirve para piel grasa?"})
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("accounts:login"), response["Location"])
        self.client.force_login(self.admin)
        self.assertEqual(self.client.post(self.ask_url, {"question": "¿Sirve para piel grasa?"}).status_code, 403)
        self.assertFalse(ProductQuestion.objects.exists())

    def test_customer_question_is_pending_and_not_public_until_approved(self):
        self.client.force_login(self.customer)
        self.client.post(self.ask_url, {"question": "¿Sirve para piel grasa?"})
        question = ProductQuestion.objects.get()
        self.assertEqual(question.status, ProductQuestion.Status.PENDING)

        page = self.client.get(self.detail_url)
        self.assertContains(page, "tus preguntas en revisión")
        self.client.logout()
        self.assertNotContains(self.client.get(self.detail_url), "¿Sirve para piel grasa?")

        self.client.force_login(self.admin)
        self.client.post(
            reverse("questions_panel:moderate", args=[question.pk]),
            {f"q{question.pk}-answer": "Sí, es libre de aceites.", f"q{question.pk}-answer_is_visible": "on", "accion": "aprobar"},
        )
        question.refresh_from_db()
        self.assertEqual(question.status, ProductQuestion.Status.APPROVED)
        self.assertEqual(question.answered_by, self.admin)
        self.client.logout()
        page = self.client.get(self.detail_url)
        self.assertContains(page, "¿Sirve para piel grasa?")
        self.assertContains(page, "Sí, es libre de aceites.")

    def test_hidden_answer_and_hidden_question(self):
        question = ProductQuestion.objects.create(
            product=self.product, user=self.customer, question="¿Cuánto dura el envase?",
            status=ProductQuestion.Status.APPROVED, answer="Unos tres meses.",
        )
        self.client.force_login(self.admin)
        url = reverse("questions_panel:moderate", args=[question.pk])
        self.client.post(url, {f"q{question.pk}-answer": "Unos tres meses.", "accion": "guardar"})  # sin visible
        self.client.logout()
        page = self.client.get(self.detail_url)
        self.assertContains(page, "¿Cuánto dura el envase?")
        self.assertNotContains(page, "Unos tres meses.")
        self.assertContains(page, "aún no ha respondido")

        self.client.force_login(self.admin)
        self.client.post(url, {f"q{question.pk}-answer": "Unos tres meses.", "accion": "ocultar"})
        self.client.logout()
        self.assertNotContains(self.client.get(self.detail_url), "¿Cuánto dura el envase?")

    def test_validation(self):
        self.client.force_login(self.customer)
        self.client.post(self.ask_url, {"question": "   corta  "})
        self.client.post(self.ask_url, {"question": "x" * 501})
        self.assertFalse(ProductQuestion.objects.exists())
        for i in range(MAX_PENDING_PER_PRODUCT):
            self.client.post(self.ask_url, {"question": f"Pregunta número {i} sobre el producto"})
        self.client.post(self.ask_url, {"question": "Pregunta número 0 sobre el producto"})
        self.client.post(self.ask_url, {"question": "Una pregunta más que no debe entrar"})
        self.assertEqual(ProductQuestion.objects.count(), MAX_PENDING_PER_PRODUCT)

    def test_inactive_product_rejects_questions(self):
        self.product.is_active = False
        self.product.save()
        self.client.force_login(self.customer)
        self.assertEqual(self.client.post(self.ask_url, {"question": "¿Vuelve a estar disponible?"}).status_code, 404)

    def test_panel_is_admin_only_and_filters(self):
        ProductQuestion.objects.create(product=self.product, user=self.customer, question="¿Pregunta pendiente aquí?")
        ProductQuestion.objects.create(
            product=self.product, user=self.customer, question="¿Pregunta aprobada aquí?", status=ProductQuestion.Status.APPROVED
        )
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(reverse("questions_panel:list")).status_code, 403)
        self.client.force_login(self.admin)
        page = self.client.get(reverse("questions_panel:list"))
        self.assertContains(page, "¿Pregunta pendiente aquí?")
        self.assertNotContains(page, "¿Pregunta aprobada aquí?")
        page = self.client.get(reverse("questions_panel:list"), {"estado": "aprobada"})
        self.assertContains(page, "¿Pregunta aprobada aquí?")
        self.assertContains(self.client.get(reverse("catalog:panel_home")), "1 por revisar")

    def test_invalid_action_and_long_answer(self):
        question = ProductQuestion.objects.create(product=self.product, user=self.customer, question="¿Pregunta de prueba?")
        self.client.force_login(self.admin)
        url = reverse("questions_panel:moderate", args=[question.pk])
        self.client.post(url, {f"q{question.pk}-answer": "ok", "accion": "borrar-todo"})
        self.client.post(url, {f"q{question.pk}-answer": "x" * 1001, "accion": "aprobar"})
        question.refresh_from_db()
        self.assertEqual((question.status, question.answer), (ProductQuestion.Status.PENDING, ""))
