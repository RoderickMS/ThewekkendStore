"""
S04 — Notificaciones por correo (Etapa 4).

Se envía un correo al cliente cuando:
- se crea el pedido (confirmación, pendiente de pago),
- se confirma el pago,
- el pedido cambia a "en preparación", "enviado" o "entregado",
- el pedido se cancela (por el cliente, el administrador o por expiración).

Mecanismo configurable (ver `config/settings.py`): `EMAIL_BACKEND` es la
consola en desarrollo y puede cambiarse a SMTP real; con
`ORDER_EMAIL_NOTIFICATIONS=False` se apagan sin tocar código.

El correo se envía con `transaction.on_commit`: solo sale si el cambio de
estado se guardó de verdad, y un fallo del servidor de correo se registra en
el log (T09) pero NUNCA revierte un pago ni un cambio de estado.
"""
import logging

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.template.loader import render_to_string
from django.urls import reverse

logger = logging.getLogger(__name__)

SUBJECTS = {
    "pendiente_pago": "Recibimos tu pedido {number}",
    "pagado": "Pago confirmado — pedido {number}",
    "en_preparacion": "Estamos preparando tu pedido {number}",
    "enviado": "Tu pedido {number} va en camino",
    "entregado": "Tu pedido {number} fue entregado",
    "cancelado": "Tu pedido {number} fue cancelado",
}
# Notas automáticas que no ameritan avisar al cliente (él mismo lo provocó).
SILENT_NOTES = ("Reemplazado por un nuevo checkout.",)


def notifications_enabled() -> bool:
    return bool(getattr(settings, "ORDER_EMAIL_NOTIFICATIONS", True))


def queue_status_email(order, status, note=""):
    if not notifications_enabled() or status not in SUBJECTS or note in SILENT_NOTES:
        return
    order_id = order.pk
    transaction.on_commit(lambda: send_status_email(order_id, status, note))


def send_status_email(order_id, status, note=""):
    """Envía el correo; devuelve True si salió. Nunca lanza excepciones."""
    from .models import Order

    try:
        order = Order.objects.select_related("user").prefetch_related("items").get(pk=order_id)
        if not order.user.email:
            return False
        site = getattr(settings, "SITE_URL", "").rstrip("/")
        context = {
            "order": order,
            "status": status,
            "status_label": dict(Order.Status.choices).get(status, status),
            "note": note,
            "order_url": site + reverse("orders:detail", args=[order.number]),
            "receipt_url": site + reverse("orders:receipt", args=[order.number]),
            "payment": getattr(order, "payment", None),
        }
        subject = "[The Weekend Store] " + SUBJECTS[status].format(number=order.number)
        message = EmailMultiAlternatives(
            subject=subject,
            body=render_to_string("emails/order_status.txt", context),
            from_email=getattr(settings, "DEFAULT_FROM_EMAIL", None),
            to=[order.user.email],
        )
        message.attach_alternative(render_to_string("emails/order_status.html", context), "text/html")
        message.send(fail_silently=False)
        return True
    except Exception:  # noqa: BLE001 — un correo nunca debe romper el flujo
        logger.exception("No se pudo enviar la notificación del pedido %s (%s)", order_id, status)
        return False
