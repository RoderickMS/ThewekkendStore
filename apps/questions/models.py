"""
Etapa 5 — Módulo 3: preguntas y respuestas sobre productos.

- Un cliente autenticado pregunta; la pregunta nace «pendiente».
- El administrador responde, aprueba u oculta la pregunta, y puede ocultar
  solo la respuesta.
- En la ficha del producto se muestran únicamente las preguntas aprobadas y,
  de ellas, las respuestas visibles.
"""
from django.conf import settings
from django.db import models

QUESTION_MIN_LENGTH = 10
QUESTION_MAX_LENGTH = 500
ANSWER_MAX_LENGTH = 1000


class ProductQuestion(models.Model):
    class Status(models.TextChoices):
        PENDING = "pendiente", "Pendiente de revisión"
        APPROVED = "aprobada", "Aprobada"
        HIDDEN = "oculta", "Oculta"

    product = models.ForeignKey(
        "catalog.Product", related_name="questions", on_delete=models.CASCADE, verbose_name="producto"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name="product_questions",
        on_delete=models.CASCADE,
        verbose_name="cliente",
    )
    question = models.TextField(max_length=QUESTION_MAX_LENGTH, verbose_name="pregunta")
    status = models.CharField(
        max_length=12, choices=Status.choices, default=Status.PENDING, verbose_name="estado"
    )
    answer = models.TextField(max_length=ANSWER_MAX_LENGTH, blank=True, verbose_name="respuesta")
    answer_is_visible = models.BooleanField(default=True, verbose_name="respuesta visible")
    answered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name="respondida por",
    )
    answered_at = models.DateTimeField(null=True, blank=True, verbose_name="respondida el")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="creada el")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "pregunta de producto"
        verbose_name_plural = "preguntas de productos"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["product", "status"])]

    def __str__(self):
        return f"{self.product}: {self.question[:60]}"

    @property
    def public_answer(self) -> str:
        """Respuesta que puede verse en la tienda ("" si no hay o está oculta)."""
        return self.answer if self.answer and self.answer_is_visible else ""
