import re

from django import forms
from django.contrib.auth.forms import UserCreationForm

from .models import Address, User

# M22 (Etapa 4): validaciones del lado del servidor con mensajes claros.
PHONE_RE = re.compile(r"^\+?[0-9][0-9 \-]{5,18}[0-9]$")
POSTAL_RE = re.compile(r"^[A-Za-z0-9 \-]{3,10}$")


def clean_phone_value(value):
    value = (value or "").strip()
    if value and not PHONE_RE.match(value):
        raise forms.ValidationError(
            "Escribe un teléfono válido: solo números, espacios o guiones (7 a 20 caracteres), ej. +507 6000-0000."
        )
    return value


def clean_unique_email(value, exclude_pk=None):
    value = (value or "").strip().lower()
    users = User.objects.filter(email__iexact=value)
    if exclude_pk:
        users = users.exclude(pk=exclude_pk)
    if value and users.exists():
        raise forms.ValidationError("Ya existe una cuenta con este correo electrónico.")
    return value


class RegisterForm(UserCreationForm):
    """Registro de clientes (M08). El rol siempre queda en 'cliente':
    un administrador se promueve manualmente desde /admin/, nunca desde
    el formulario público de registro (evita escalada de privilegios)."""

    email = forms.EmailField(required=True, label="Correo electrónico")
    phone = forms.CharField(required=False, label="Teléfono")

    class Meta:
        model = User
        fields = ["username", "first_name", "last_name", "email", "phone"]

    def clean_email(self):
        return clean_unique_email(self.cleaned_data.get("email"))

    def clean_phone(self):
        return clean_phone_value(self.cleaned_data.get("phone"))

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = User.Role.CLIENTE
        user.email = self.cleaned_data["email"]
        user.phone = self.cleaned_data.get("phone", "")
        if commit:
            user.save()
        return user


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["first_name", "last_name", "email", "phone"]
        labels = {
            "first_name": "Nombre",
            "last_name": "Apellido",
            "email": "Correo electrónico",
            "phone": "Teléfono",
        }

    def clean_email(self):
        email = self.cleaned_data.get("email")
        if not email:
            raise forms.ValidationError("El correo es necesario para avisarte del estado de tus pedidos.")
        return clean_unique_email(email, exclude_pk=self.instance.pk)

    def clean_phone(self):
        return clean_phone_value(self.cleaned_data.get("phone"))


class AddressForm(forms.ModelForm):
    class Meta:
        model = Address
        fields = [
            "full_name",
            "line1",
            "line2",
            "city",
            "state",
            "postal_code",
            "country",
            "phone",
            "is_default",
        ]
        labels = {
            "full_name": "Nombre completo",
            "line1": "Dirección",
            "line2": "Referencia / apto (opcional)",
            "city": "Ciudad",
            "state": "Provincia / estado",
            "postal_code": "Código postal",
            "country": "País",
            "phone": "Teléfono de contacto",
            "is_default": "Usar como dirección predeterminada",
        }

    def clean_full_name(self):
        value = (self.cleaned_data.get("full_name") or "").strip()
        if len(value) < 3:
            raise forms.ValidationError("Escribe el nombre completo de quien recibe (mínimo 3 caracteres).")
        return value

    def clean_line1(self):
        value = (self.cleaned_data.get("line1") or "").strip()
        if len(value) < 5:
            raise forms.ValidationError("La dirección es muy corta; incluye calle, edificio o casa.")
        return value

    def clean_city(self):
        value = (self.cleaned_data.get("city") or "").strip()
        if len(value) < 2:
            raise forms.ValidationError("Escribe la ciudad.")
        return value

    def clean_postal_code(self):
        value = (self.cleaned_data.get("postal_code") or "").strip()
        if value and not POSTAL_RE.match(value):
            raise forms.ValidationError("El código postal solo admite letras, números y guiones (3 a 10).")
        return value

    def clean_phone(self):
        return clean_phone_value(self.cleaned_data.get("phone"))
