from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import User
from apps.testing import make_user

from .forms import ShippingZoneForm
from .models import ShippingZone


class ShippingZonePanelTests(TestCase):
    def setUp(self):
        self.admin = make_user("admin1", role=User.Role.ADMIN)
        self.client.force_login(self.admin)

    def test_customer_and_guest_cannot_manage_zones(self):
        zone = ShippingZone.objects.create(name="Ciudad", rate=Decimal("3"))
        self.client.force_login(make_user("cliente"))
        for url in (reverse("shipping_panel:list"), reverse("shipping_panel:create")):
            self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.post(reverse("shipping_panel:toggle", args=[zone.pk])).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(reverse("shipping_panel:list")).status_code, 302)

    def test_admin_creates_edits_and_toggles_zone(self):
        response = self.client.post(
            reverse("shipping_panel:create"),
            {"name": " Ciudad  de Panamá ", "rate": "3.50", "free_over": "45", "estimated_days": "1 día", "is_active": "on", "order": "0"},
        )
        self.assertRedirects(response, reverse("shipping_panel:list"))
        zone = ShippingZone.objects.get()
        self.assertEqual(zone.name, "Ciudad de Panamá")
        self.client.post(reverse("shipping_panel:edit", args=[zone.pk]), {"name": zone.name, "rate": "4.00", "order": "1", "is_active": "on"})
        zone.refresh_from_db()
        self.assertEqual(zone.rate, Decimal("4.00"))
        self.client.post(reverse("shipping_panel:toggle", args=[zone.pk]))
        zone.refresh_from_db()
        self.assertFalse(zone.is_active)
        self.assertContains(self.client.get(reverse("shipping_panel:list")), "inactiva")

    def test_validation(self):
        ShippingZone.objects.create(name="Interior", rate=Decimal("7"))
        cases = [
            ({"name": "interior", "rate": "1", "order": "0"}, "name", "Ya existe una zona"),
            ({"name": "Norte", "rate": "-1", "order": "0"}, "rate", ""),
            ({"name": "Norte", "rate": "1000", "order": "0"}, "rate", ""),
            ({"name": "Norte", "rate": "abc", "order": "0"}, "rate", ""),
            ({"name": "Gratis", "rate": "0", "free_over": "20", "order": "0"}, "free_over", "ya es gratuita"),
            ({"name": "No", "rate": "1", "order": "0"}, "name", "al menos 3"),
        ]
        for data, field, text in cases:
            form = ShippingZoneForm(data)
            self.assertFalse(form.is_valid(), data)
            self.assertIn(field, form.errors)
            if text:
                self.assertIn(text, form.errors[field][0])
        response = self.client.post(reverse("shipping_panel:create"), {"name": "", "rate": "", "order": "0"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Revisa los campos")

    def test_form_has_browser_validation_attributes(self):
        html = self.client.get(reverse("shipping_panel:create")).content.decode()
        self.assertIn('min="0"', html)
        self.assertIn('step="0.01"', html)
        self.assertIn("required", html)
