from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import User
from apps.testing import make_user

from .models import GiftWrapOption
from .services import GiftWrapError, clean_message, resolve_gift


class GiftWrapServiceTests(TestCase):
    def test_clean_message_removes_control_chars_and_extra_spaces(self):
        self.assertEqual(clean_message("  Hola\x00   mundo \n\n  te quiero  "), "Hola mundo\nte quiero")

    def test_resolve_gift(self):
        wrap = GiftWrapOption.objects.create(name="Caja", price=Decimal("5"))
        self.assertEqual(resolve_gift("", ""), (None, ""))
        self.assertEqual(resolve_gift(str(wrap.pk), " Hola "), (wrap, "Hola"))
        with self.assertRaises(GiftWrapError):
            resolve_gift("", "Hola")
        with self.assertRaises(GiftWrapError):
            resolve_gift("9999")


class GiftWrapPanelTests(TestCase):
    def setUp(self):
        self.client.force_login(make_user("admin1", role=User.Role.ADMIN))

    def test_permissions(self):
        option = GiftWrapOption.objects.create(name="Caja", price=Decimal("5"))
        self.client.force_login(make_user("cliente"))
        self.assertEqual(self.client.get(reverse("giftwrap_panel:list")).status_code, 403)
        self.assertEqual(self.client.post(reverse("giftwrap_panel:edit", args=[option.pk]), {}).status_code, 403)

    def test_admin_crud(self):
        response = self.client.post(
            reverse("giftwrap_panel:create"),
            {"name": "Bolsa kraft", "description": "Con lazo", "price": "2.50", "allows_message": "on", "is_active": "on", "order": "0"},
        )
        self.assertRedirects(response, reverse("giftwrap_panel:list"))
        option = GiftWrapOption.objects.get()
        self.assertContains(self.client.get(reverse("giftwrap_panel:list")), "Bolsa kraft")
        self.client.post(reverse("giftwrap_panel:toggle", args=[option.pk]))
        option.refresh_from_db()
        self.assertFalse(option.is_active)

    def test_validation(self):
        GiftWrapOption.objects.create(name="Caja", price=Decimal("5"))
        for data in (
            {"name": "CAJA", "price": "1", "order": "0"},
            {"name": "Nueva", "price": "-2", "order": "0"},
            {"name": "Nueva", "price": "", "order": "0"},
        ):
            response = self.client.post(reverse("giftwrap_panel:create"), data)
            self.assertEqual(response.status_code, 200, data)
        self.assertEqual(GiftWrapOption.objects.count(), 1)
