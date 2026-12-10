from .models import MESSAGE_MAX_LENGTH, GiftWrapOption


class GiftWrapError(Exception):
    """Error con un mensaje apto para mostrar al cliente."""


def active_options():
    return GiftWrapOption.objects.filter(is_active=True)


def clean_message(text) -> str:
    """Normaliza el mensaje: sin espacios sobrantes ni caracteres de control."""
    text = "".join(ch for ch in str(text or "") if ch == "\n" or ch.isprintable())
    lines = [" ".join(line.split()) for line in text.strip().splitlines()]
    return "\n".join(line for line in lines if line)


def resolve_gift(option_id, message=""):
    """Valida en servidor el empaque y el mensaje. Devuelve `(opción|None, mensaje)`.

    - Sin empaque no se acepta mensaje (no habría tarjeta donde escribirlo).
    - La opción debe estar activa y admitir mensaje si se envía uno.
    """
    message = clean_message(message)
    if len(message) > MESSAGE_MAX_LENGTH:
        raise GiftWrapError(f"El mensaje de regalo puede tener como máximo {MESSAGE_MAX_LENGTH} caracteres.")
    if not option_id:
        if message:
            raise GiftWrapError("Para incluir un mensaje elige primero un empaque de regalo.")
        return None, ""
    try:
        option = active_options().get(pk=int(option_id))
    except (TypeError, ValueError, GiftWrapOption.DoesNotExist):
        raise GiftWrapError("El empaque elegido ya no está disponible. Elige otro o continúa sin empaque.") from None
    if message and not option.allows_message:
        raise GiftWrapError(f"El empaque «{option.name}» no incluye tarjeta con mensaje.")
    return option, message
