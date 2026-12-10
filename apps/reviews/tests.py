"""C03 — reseñas solo para productos de pedidos ENTREGADOS del cliente."""
from django.test import TestCase
from django.urls import reverse

from apps.testing import FakePayPalMixin, deliver, make_paid_order, make_user, make_variant

from .models import Review
from .services import can_review, rating_summary


class ReviewTests(FakePayPalMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.admin = make_user("jefe", role="administrador")
        self.ana = make_user("ana")
        self.variant = make_variant(stock=5, name="Sérum")
        self.product = self.variant.product
        self.order = make_paid_order(self.ana, (self.variant, 1))
        self.url = reverse("reviews:submit", args=[self.product.slug])

    def test_cannot_review_until_delivered(self):
        self.assertFalse(can_review(self.ana, self.product))
        self.client.force_login(self.ana)
        self.assertEqual(self.client.post(self.url, {"rating": 5}).status_code, 403)
        self.assertFalse(Review.objects.exists())
        page = self.client.get(self.product.get_absolute_url())
        self.assertContains(page, "Podrás reseñar este producto")

    def test_review_after_delivery_and_edit(self):
        deliver(self.order, self.admin)
        self.assertTrue(can_review(self.ana, self.product))
        self.client.force_login(self.ana)
        self.assertContains(self.client.get(self.product.get_absolute_url()), "publicar reseña")
        self.client.post(self.url, {"rating": 4, "comment": "Muy bueno"})
        self.client.post(self.url, {"rating": 5, "comment": "Excelente"})
        review = Review.objects.get()
        self.assertEqual((review.rating, review.comment), (5, "Excelente"))
        self.assertEqual(rating_summary(self.product), {"average": 5.0, "count": 1, "stars": 5})
        page = self.client.get(self.product.get_absolute_url())
        self.assertContains(page, "Excelente")
        self.assertContains(page, "compra verificada")

    def test_invalid_rating_is_rejected_with_message(self):
        deliver(self.order, self.admin)
        self.client.force_login(self.ana)
        response = self.client.post(self.url, {"rating": 9}, follow=True)
        self.assertContains(response, "La calificación debe estar entre 1 y 5")
        self.assertFalse(Review.objects.exists())

    def test_other_customers_and_admins_cannot_review(self):
        deliver(self.order, self.admin)
        self.client.force_login(make_user("luis"))
        self.assertEqual(self.client.post(self.url, {"rating": 1}).status_code, 403)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.post(self.url, {"rating": 1}).status_code, 403)
        self.assertFalse(Review.objects.exists())

    def test_hidden_reviews_do_not_count(self):
        deliver(self.order, self.admin)
        Review.objects.create(product=self.product, user=self.ana, rating=1, is_visible=False)
        self.assertEqual(rating_summary(self.product)["count"], 0)

    def test_delivered_order_links_to_review(self):
        deliver(self.order, self.admin)
        self.client.force_login(self.ana)
        page = self.client.get(reverse("orders:detail", args=[self.order.number]))
        self.assertContains(page, "reseña tus productos")
