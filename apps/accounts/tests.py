"""M22 — validaciones de formularios con mensajes claros (servidor)."""
from django.test import TestCase
from django.urls import reverse

from apps.accounts.forms import AddressForm, ProfileForm, RegisterForm
from apps.testing import make_user, make_variant


class FormValidationTests(TestCase):
    def test_address_form_messages(self):
        form = AddressForm(data={"full_name": "A", "line1": "x", "city": "", "country": "Panamá", "phone": "abc", "postal_code": "@@"})
        self.assertFalse(form.is_valid())
        self.assertIn("mínimo 3", form.errors["full_name"][0])
        self.assertIn("muy corta", form.errors["line1"][0])
        self.assertIn("teléfono válido", form.errors["phone"][0])
        self.assertIn("código postal", form.errors["postal_code"][0])
        ok = AddressForm(data={"full_name": "Ana Pérez", "line1": "Calle 50, Edif. Sol", "city": "Panamá", "country": "Panamá", "phone": "+507 6000-0000"})
        self.assertTrue(ok.is_valid(), ok.errors)

    def test_register_rejects_duplicate_email(self):
        make_user("ana")  # ana@example.com
        form = RegisterForm(data={"username": "ana2", "email": "ANA@example.com", "password1": "Clave-segura-123", "password2": "Clave-segura-123"})
        self.assertFalse(form.is_valid())
        self.assertIn("Ya existe una cuenta", form.errors["email"][0])

    def test_profile_requires_unique_email(self):
        make_user("luis")
        ana = make_user("ana")
        form = ProfileForm(data={"email": "luis@example.com"}, instance=ana)
        self.assertFalse(form.is_valid())
        self.assertTrue(ProfileForm(data={"email": "ana@example.com"}, instance=ana).is_valid())
        self.assertFalse(ProfileForm(data={"email": ""}, instance=ana).is_valid())


class CartQuantityValidationTests(TestCase):
    def setUp(self):
        self.variant = make_variant(stock=5)

    def test_non_numeric_and_excessive_quantities(self):
        url = reverse("carts:add")
        response = self.client.post(url, {"variant_id": self.variant.pk, "quantity": "dos"}, follow=True)
        self.assertContains(response, "debe ser un número entero")
        response = self.client.post(url, {"variant_id": self.variant.pk, "quantity": "500"}, follow=True)
        self.assertContains(response, "como máximo 99")
        response = self.client.post(url, {"variant_id": self.variant.pk, "quantity": "-1"}, follow=True)
        self.assertContains(response, "al menos 1")
        self.assertContains(self.client.get(reverse("catalog:home")), "carrito (0)")
