from .models import ShippingZone


class ShippingError(Exception):
    """Error con un mensaje apto para mostrar al cliente."""


def active_zones():
    return ShippingZone.objects.filter(is_active=True)


def shipping_required() -> bool:
    """Si hay zonas activas, el cliente debe elegir una para comprar."""
    return active_zones().exists()


def resolve_zone(zone_id):
    """Zona elegida, validada en servidor: debe existir y estar activa.

    Devuelve None si no hay zonas configuradas (la tienda no cobra envío)."""
    if not zone_id:
        if shipping_required():
            raise ShippingError("Selecciona una zona de envío.")
        return None
    try:
        return active_zones().get(pk=int(zone_id))
    except (TypeError, ValueError, ShippingZone.DoesNotExist):
        raise ShippingError(
            "La zona de envío elegida ya no está disponible. Elige otra para continuar."
        ) from None
