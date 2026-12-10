from django import forms

from .models import Review


class ReviewForm(forms.ModelForm):
    rating = forms.TypedChoiceField(
        label="Calificación",
        coerce=int,
        choices=[(5, "5 — excelente"), (4, "4 — muy bueno"), (3, "3 — bueno"), (2, "2 — regular"), (1, "1 — malo")],
        error_messages={
            "required": "Elige una calificación de 1 a 5.",
            "invalid_choice": "La calificación debe estar entre 1 y 5.",
        },
    )

    class Meta:
        model = Review
        fields = ["rating", "comment"]
        labels = {"comment": "Comentario (opcional)"}
        widgets = {"comment": forms.Textarea(attrs={"rows": 4, "maxlength": 1000})}

    def clean_comment(self):
        comment = (self.cleaned_data.get("comment") or "").strip()
        if len(comment) > 1000:
            raise forms.ValidationError("El comentario no puede superar los 1000 caracteres.")
        return comment
