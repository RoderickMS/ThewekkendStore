"""Etapa 5: opciones del checkout (zona de envío y empaque de regalo)."""
from django import forms

from apps.giftwrap.models import MESSAGE_MAX_LENGTH
from apps.giftwrap.services import GiftWrapError, resolve_gift
from apps.shipping.services import ShippingError, resolve_zone


class CheckoutOptionsForm(forms.Form):
    """Las reglas viven en los servicios (`resolve_zone`, `resolve_gift`), que
    vuelven a ejecutarse dentro de `create_order_from_cart`."""

    shipping_zone = forms.CharField(required=False)
    gift_wrap = forms.CharField(required=False)
    gift_message = forms.CharField(required=False, max_length=MESSAGE_MAX_LENGTH + 50, strip=False)

    def clean(self):
        cleaned = super().clean()
        try:
            cleaned["zone"] = resolve_zone(cleaned.get("shipping_zone"))
        except ShippingError as exc:
            self.add_error("shipping_zone", str(exc))
        try:
            cleaned["wrap"], cleaned["gift_message"] = resolve_gift(
                cleaned.get("gift_wrap"), cleaned.get("gift_message", "")
            )
        except GiftWrapError as exc:
            self.add_error("gift_message" if "mensaje" in str(exc) else "gift_wrap", str(exc))
        return cleaned
