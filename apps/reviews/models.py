"""
C03 — Reseñas de productos (Etapa 4).

Solo puede reseñar un cliente que tenga el producto en un pedido ENTREGADO
(regla validada en servidor en `apps.reviews.services.can_review`). Una
reseña por cliente y producto; puede editarse. El administrador puede
ocultarla desde /admin/ sin borrarla.
"""
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class Review(models.Model):
    product = models.ForeignKey(
        "catalog.Product", related_name="reviews", on_delete=models.CASCADE, verbose_name="producto"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, related_name="reviews", on_delete=models.CASCADE, verbose_name="cliente"
    )
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)], verbose_name="calificación"
    )
    comment = models.TextField(max_length=1000, blank=True, verbose_name="comentario")
    is_visible = models.BooleanField(default=True, verbose_name="visible")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "reseña"
        verbose_name_plural = "reseñas"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["product", "user"], name="one_review_per_user_product"),
            models.CheckConstraint(
                condition=models.Q(rating__gte=1, rating__lte=5), name="review_rating_1_5"
            ),
        ]

    def __str__(self):
        return f"{self.product} — {self.rating}/5 ({self.user})"

    @property
    def stars(self) -> str:
        return "★" * self.rating + "☆" * (5 - self.rating)
