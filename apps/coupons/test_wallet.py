"""Extra: «mis cupones» (guardar códigos para usarlos después)."""
from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.testing import FakePayPalMixin, make_paid_order, make_user, make_variant

from .models import Coupon, SavedCoupon


class WalletTests(FakePayPalMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.user = make_user("dani")
        self.client.force_login(self.user)
        self.coupon = Coupon.objects.create(code="FINDE10", value=Decimal("10"), description="10% el finde")
        self.url = reverse("coupons:wallet")

    def _save(self, code):
        return self.client.post(reverse("coupons:save"), {"code": code}, follow=True)

    def test_customer_saves_and_sees_coupon(self):
        response = self._save("  finde10 ")
        self.assertContains(response, "Guardaste el cupón FINDE10")
        self.assertTrue(SavedCoupon.objects.filter(user=self.user, coupon=self.coupon).exists())
        self.assertContains(response, "10% el finde")
        self.assertContains(response, "usar en mi carrito")
        self.assertContains(self._save("FINDE10"), "Ya tienes «FINDE10»")
        self.assertEqual(SavedCoupon.objects.count(), 1)

    def test_invalid_codes_are_not_saved(self):
        Coupon.objects.create(code="VIEJO", value=Decimal("5"), valid_until=timezone.now() - timedelta(days=1),
                              valid_from=timezone.now() - timedelta(days=5))
        Coupon.objects.create(code="APAGADO", value=Decimal("5"), is_active=False)
        self.assertContains(self._save("NOEXISTE"), "no existe o no está activo")
        self.assertContains(self._save("APAGADO"), "no existe o no está activo")
        self.assertContains(self._save("VIEJO"), "venció")
        self.assertContains(self._save(""), "Escribe el código")
        self.assertFalse(SavedCoupon.objects.exists())

    def test_expired_disabled_or_used_up_coupons_disappear(self):
        SavedCoupon.objects.create(user=self.user, coupon=self.coupon)
        Coupon.objects.filter(pk=self.coupon.pk).update(valid_until=timezone.now() - timedelta(minutes=1))
        response = self.client.get(self.url)
        self.assertContains(response, "FINDE10 (venció)")
        self.assertFalse(SavedCoupon.objects.exists())

        other = Coupon.objects.create(code="OTRO", value=Decimal("5"))
        SavedCoupon.objects.create(user=self.user, coupon=other)
        other.is_active = False
        other.save()
        self.client.get(self.url)
        self.assertFalse(SavedCoupon.objects.exists())

    def test_coupon_leaves_wallet_after_using_all_personal_uses(self):
        coupon = Coupon.objects.create(code="UNAVEZ", value=Decimal("10"), max_uses_per_user=1)
        SavedCoupon.objects.create(user=self.user, coupon=coupon)
        page = self.client.get(self.url)
        self.assertContains(page, "te queda 1 uso")
        make_paid_order(self.user, (make_variant(stock=5, price="20.00"), 1), coupon_code="UNAVEZ")
        page = self.client.get(self.url)
        self.assertContains(page, "ya lo usaste todas las veces permitidas")
        self.assertFalse(SavedCoupon.objects.filter(coupon=coupon).exists())

    def test_use_from_wallet_applies_to_cart_and_cart_lists_saved(self):
        variant = make_variant(stock=5, price="40.00")
        self.client.post(reverse("carts:add"), {"variant_id": variant.pk, "quantity": 1})
        SavedCoupon.objects.create(user=self.user, coupon=self.coupon)
        cart = self.client.get(reverse("carts:detail"))
        self.assertContains(cart, "tus cupones guardados")
        response = self.client.post(reverse("carts:coupon_apply"), {"code": "FINDE10"}, follow=True)
        self.assertContains(response, "Cupón FINDE10 aplicado")
        self.assertContains(self.client.get(self.url), "aplicado en tu carrito")

    def test_remove_only_own_coupon(self):
        mine = SavedCoupon.objects.create(user=self.user, coupon=self.coupon)
        theirs = SavedCoupon.objects.create(user=make_user("otra"), coupon=self.coupon)
        self.assertEqual(self.client.post(reverse("coupons:remove", args=[theirs.pk])).status_code, 404)
        self.client.post(reverse("coupons:remove", args=[mine.pk]))
        self.assertEqual(list(SavedCoupon.objects.all()), [theirs])

    def test_permissions_and_menu(self):
        self.assertContains(self.client.get(reverse("catalog:home")), "mis cupones")
        self.client.force_login(make_user("jefa", role=User.Role.ADMIN))
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(self.url).status_code, 302)
        self.assertEqual(self.client.post(reverse("coupons:save"), {"code": "FINDE10"}).status_code, 302)
