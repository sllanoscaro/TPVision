"""Procesamiento de los eventos del webhook de WhatsApp, ya verificados
(decisiones 5 y 6 del diseño).

- `statuses[]`: avanza el estado de entrega del mensaje con ese `wamid`, sin
  retroceder.
- `messages[]`: guarda el mensaje entrante una sola vez y, si es nuevo, encola la
  respuesta automática (a lo más una cada 24 horas por número). El toque de un
  botón de suscripción o de baja cambia el consentimiento del cliente en vez de eso.
"""

import logging
from datetime import UTC, datetime, timedelta

from django.db import connection, transaction
from django.utils import timezone

from customers.models import Customer

from .cloud_api import error_reason, masked
from .models import AutoReplyThrottle, DeliveryStatus as D, InboundMessage, MessageKind, OutgoingMessage, WhatsAppSettings
from .subscriptions import action_for, apply_button, withdraw_if_stopped

logger = logging.getLogger(__name__)

AUTO_REPLY_EVERY = timedelta(hours=24)
AUTO_REPLY_TEXT = (
    "Hola, este número solo envía avisos automáticos. "
    "Para hacer un pedido o cualquier consulta, escríbenos aquí: https://wa.me/{number}"
)

# Estado de Meta -> estados desde los que se puede avanzar a él.
ADVANCES = {
    "delivered": (D.DELIVERED, (D.SENT,)),
    "read": (D.READ, (D.SENT, D.DELIVERED)),
    # Un fallo informado por Meta solo vale mientras no figure como entregado.
    "failed": (D.FAILED, (D.SENT,)),
}


def process(payload: dict) -> None:
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            if change.get("field") != "messages":
                continue
            value = change.get("value") or {}
            for status in value.get("statuses") or []:
                apply_status(status)
            for message in value.get("messages") or []:
                receive_message(message)


def apply_status(status: dict) -> bool:
    """Avanza el estado del mensaje saliente. Devuelve si cambió algo."""
    advance = ADVANCES.get(status.get("status"))
    wamid = status.get("id")
    if advance is None or not wamid:
        return False
    new_status, allowed_from = advance
    fields = {"status": new_status, "updated_at": timezone.now()}
    if new_status == D.FAILED:
        error = (status.get("errors") or [{}])[0]
        code = error.get("code")
        details = (error.get("error_data") or {}).get("details") or error.get("message") or ""
        fields["error_code"] = str(code or "")
        fields["error_reason"] = error_reason(code, details)[1] if code else "Meta no pudo entregar el mensaje."
    with transaction.atomic():
        changed = bool(OutgoingMessage.objects.filter(wamid=wamid, status__in=allowed_from).update(**fields))
        if changed and new_status == D.FAILED:
            withdraw_if_stopped(OutgoingMessage.objects.select_related("customer").get(wamid=wamid))
    return changed


# Tipos de mensaje entrante que no reciben la respuesta automática.
NO_REPLY_TYPES = {"reaction"}


def _text_of(message: dict) -> str:
    kind = message.get("type")
    body = message.get(kind) if isinstance(message.get(kind), dict) else {}
    if kind == "text":
        return body.get("body", "")
    if kind == "button":
        return body.get("text", "")
    if kind == "interactive":
        reply = body.get("button_reply") or body.get("list_reply") or {}
        return reply.get("title", "")
    if kind == "reaction":
        return body.get("emoji", "")
    # Fotos, documentos y videos pueden traer una leyenda.
    return body.get("caption", "")


def _sent_at(message: dict) -> datetime:
    try:
        return datetime.fromtimestamp(int(message["timestamp"]), tz=UTC)
    except (KeyError, TypeError, ValueError):
        return timezone.now()


def receive_message(message: dict) -> InboundMessage | None:
    """Guarda el mensaje entrante. Si Meta lo repite, no hace nada."""
    wamid = message.get("id")
    sender = message.get("from")
    if not wamid or not sender:
        return None
    phone = "+" + sender.lstrip("+")
    with transaction.atomic():
        inbound, created = InboundMessage.objects.get_or_create(
            wamid=wamid,
            defaults={
                "phone": phone,
                "customer": Customer.objects.filter(phone=phone).first(),
                "type": (message.get("type") or "unknown")[:30],
                "text": _text_of(message),
                "sent_at": _sent_at(message),
            },
        )
        if not created:
            return None
        logger.info("WhatsApp: mensaje entrante de %s (%s)", masked(phone), inbound.type)
        action = action_for(message)
        if action is not None:
            apply_button(inbound, action)
        # Una reacción con emoji (p. ej., 👍 a un aviso) no se responde.
        elif inbound.type not in NO_REPLY_TYPES:
            queue_auto_reply(phone)
    return inbound


def queue_auto_reply(phone: str) -> OutgoingMessage | None:
    """Encola la respuesta automática si hay contacto configurado y el número no
    la recibió en las últimas 24 horas. El límite se reserva con un único
    INSERT ... ON CONFLICT atómico: dos mensajes simultáneos no dan dos respuestas."""
    contact = WhatsAppSettings.load().admin_phone
    if not contact:
        return None
    now = timezone.now()
    table = AutoReplyThrottle._meta.db_table
    with connection.cursor() as cursor:
        cursor.execute(
            f"""
            INSERT INTO {table} (phone, last_sent_at) VALUES (%s, %s)
            ON CONFLICT (phone) DO UPDATE SET last_sent_at = EXCLUDED.last_sent_at
            WHERE {table}.last_sent_at <= %s
            RETURNING id
            """,
            [phone, now, now - AUTO_REPLY_EVERY],
        )
        reserved = cursor.fetchone() is not None
    if not reserved:
        return None
    return OutgoingMessage.objects.create(
        kind=MessageKind.AUTO_REPLY,
        phone=phone,
        text=AUTO_REPLY_TEXT.format(number=contact.removeprefix("+")),
    )
