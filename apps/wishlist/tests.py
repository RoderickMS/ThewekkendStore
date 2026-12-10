"""S06 — favoritos: solo clientes autenticados y sin afectar inventario."""
from django.test import TestCase
from django.urls import reverse

from apps.inventory.models import StockReservation
from apps.testing import make_user, make_variant

from .models import WishlistItem


class WishlistTests(TestCase):
    def setUp(self):
        self.variant = make_variant(stock=2, name="Gloss")
        self.product = self.variant.product
        self.url = reverse("wishlist:toggle", args=[self.product.pk])

    def test_toggle_and_list(self):
        ana = make_user("ana")
        self.client.force_login(ana)
        self.client.post(self.url)
        self.assertTrue(WishlistItem.objects.filter(user=ana, product=self.product).exists())
        self.assertContains(self.client.get(reverse("wishlist:list")), "gloss")
        self.assertContains(self.client.get(self.product.get_absolute_url()), "en tus favoritos")
        self.client.post(self.url)
        self.assertFalse(WishlistItem.objects.exists())

    def test_does_not_touch_inventory(self):
        self.client.force_login(make_user("ana"))
        self.client.post(self.url)
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock_quantity, 2)
        self.assertFalse(StockReservation.objects.exists())

    def test_guest_is_sent_to_login(self):
        response = self.client.post(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("accounts:login"), response["Location"])
        self.assertEqual(self.client.get(reverse("wishlist:list")).status_code, 302)

    def test_admin_gets_403_and_lists_are_private(self):
        self.client.force_login(make_user("jefe", role="administrador"))
        self.assertEqual(self.client.post(self.url).status_code, 403)
        WishlistItem.objects.create(user=make_user("ana"), product=self.product)
        self.client.force_login(make_user("luis"))
        self.assertNotContains(self.client.get(reverse("wishlist:list")), "gloss")

    def test_external_next_is_ignored(self):
        self.client.force_login(make_user("ana"))
        response = self.client.post(self.url, {"next": "https://evil.example.com/"})
        self.assertEqual(response["Location"], self.product.get_absolute_url())
