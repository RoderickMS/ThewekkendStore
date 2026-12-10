from django.db import transaction
from django.utils import timezone

from apps.giftwrap.services import clean_message

from .models import ANSWER_MAX_LENGTH, QUESTION_MAX_LENGTH, QUESTION_MIN_LENGTH, ProductQuestion

# Evita que un cliente llene de preguntas un producto mientras nadie modera.
MAX_PENDING_PER_PRODUCT = 3


class QuestionError(Exception):
    """Error con un mensaje apto para mostrar al usuario."""


def clean_text(text) -> str:
    return clean_message(text)


def ask_question(user, product, text) -> ProductQuestion:
    if not product.is_active:
        raise QuestionError("Este producto no está disponible.")
    text = clean_text(text)
    if len(text) < QUESTION_MIN_LENGTH:
        raise QuestionError(f"Escribe tu pregunta con al menos {QUESTION_MIN_LENGTH} caracteres.")
    if len(text) > QUESTION_MAX_LENGTH:
        raise QuestionError(f"La pregunta puede tener como máximo {QUESTION_MAX_LENGTH} caracteres.")
    pending = ProductQuestion.objects.filter(
        user=user, product=product, status=ProductQuestion.Status.PENDING
    )
    if pending.filter(question__iexact=text).exists():
        raise QuestionError("Ya enviaste esa pregunta; está esperando la revisión de la tienda.")
    if pending.count() >= MAX_PENDING_PER_PRODUCT:
        raise QuestionError(
            f"Tienes {MAX_PENDING_PER_PRODUCT} preguntas pendientes sobre este producto. "
            "Espera a que la tienda las revise para enviar otra."
        )
    return ProductQuestion.objects.create(user=user, product=product, question=text)


ACTIONS = {
    "aprobar": ProductQuestion.Status.APPROVED,
    "ocultar": ProductQuestion.Status.HIDDEN,
    "pendiente": ProductQuestion.Status.PENDING,
    "guardar": None,  # solo guarda la respuesta, sin cambiar el estado
}


@transaction.atomic
def moderate(question, admin, *, action, answer=None, answer_is_visible=True) -> ProductQuestion:
    """Responde y/o cambia el estado de una pregunta (solo administradores)."""
    if action not in ACTIONS:
        raise QuestionError("Acción no válida.")
    question = ProductQuestion.objects.select_for_update().get(pk=question.pk)
    if answer is not None:
        answer = clean_text(answer)
        if len(answer) > ANSWER_MAX_LENGTH:
            raise QuestionError(f"La respuesta puede tener como máximo {ANSWER_MAX_LENGTH} caracteres.")
        if answer != question.answer:
            question.answer = answer
            question.answered_by = admin if answer else None
            question.answered_at = timezone.now() if answer else None
    question.answer_is_visible = bool(answer_is_visible)
    new_status = ACTIONS[action]
    if new_status is not None:
        question.status = new_status
    question.save()
    return question
