from django import forms

from apps.ui import TailwindFormMixin

from .models import ANSWER_MAX_LENGTH, QUESTION_MAX_LENGTH, QUESTION_MIN_LENGTH
from .services import clean_text


class QuestionForm(TailwindFormMixin, forms.Form):
    question = forms.CharField(
        label="Tu pregunta",
        max_length=QUESTION_MAX_LENGTH,
        widget=forms.Textarea(
            attrs={
                "rows": 3,
                "required": True,
                "minlength": QUESTION_MIN_LENGTH,
                "placeholder": "Ej. ¿Sirve para piel sensible?",
            }
        ),
        error_messages={
            "required": "Escribe tu pregunta.",
            "max_length": f"La pregunta puede tener como máximo {QUESTION_MAX_LENGTH} caracteres.",
        },
    )

    def clean_question(self):
        text = clean_text(self.cleaned_data["question"])
        if len(text) < QUESTION_MIN_LENGTH:
            raise forms.ValidationError(f"Escribe tu pregunta con al menos {QUESTION_MIN_LENGTH} caracteres.")
        return text


class AnswerForm(TailwindFormMixin, forms.Form):
    answer = forms.CharField(
        label="Respuesta",
        required=False,
        max_length=ANSWER_MAX_LENGTH,
        widget=forms.Textarea(attrs={"rows": 3, "placeholder": "Escribe la respuesta de la tienda"}),
        error_messages={"max_length": f"La respuesta puede tener como máximo {ANSWER_MAX_LENGTH} caracteres."},
    )
    answer_is_visible = forms.BooleanField(label="Mostrar la respuesta en la tienda", required=False)
