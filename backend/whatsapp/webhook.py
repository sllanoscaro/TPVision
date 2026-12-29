"""Procesamiento de los eventos del webhook de WhatsApp, ya verificados
(decisiones 5 y 6 del diseño).

- `statuses[]`: avanza el estado de entrega del mensaje con ese `wamid`, sin
  retroceder.
- `messages[]`: guarda el mensaje entrante una sola vez y, si es nuevo, encola la
  respuesta automática (a lo más una cada 24 horas por número). El toque de un
  botón de suscripción o de baja cambia el consentimiento del cliente en vez de eso,
  y un formulario de pedido o un botón de un resumen los procesa `ordering`.
"""

import json
import logging
from datetime import UTC, datetime

from django.db import transaction
from django.utils import timezone

from customers.models import Customer

from . import ordering
from .auto_reply import queue_auto_reply
from .cloud_api import error_reason, masked
from .models import DeliveryStatus as D, InboundMessage, OutgoingMessage
from .subscriptions import action_for, apply_button, withdraw_if_stopped

logger = logging.getLogger(__name__)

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


def _form_data(message: dict) -> dict | None:
    """Datos de la respuesta de un formulario, que Meta envía como un texto JSON."""
    interactive = message.get("interactive")
    if message.get("type") != "interactive" or not isinstance(interactive, dict):
        return None
    if interactive.get("type") != "nfm_reply":
        return None
    try:
        data = json.loads((interactive.get("nfm_reply") or {}).get("response_json") or "{}")
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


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
                "data": _form_data(message),
                "sent_at": _sent_at(message),
            },
        )
        if not created:
            return None
        logger.info("WhatsApp: mensaje entrante de %s (%s)", masked(phone), inbound.type)
        action = action_for(message)
        if action is not None:
            apply_button(inbound, action)
        elif ordering.handle(inbound, message):
            pass
        # Una reacción con emoji (p. ej., 👍 a un aviso) no se responde.
        elif inbound.type not in NO_REPLY_TYPES:
            queue_auto_reply(phone, inbound.customer)
    return inbound
