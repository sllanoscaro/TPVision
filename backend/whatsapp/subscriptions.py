"""Suscripción y baja de los avisos de cargamento desde WhatsApp (decisiones 7 y 8
del diseño del change avisos-de-cargamento-whatsapp)."""

import logging

from customers.consent import set_shipment_notices
from customers.models import ConsentSource, ShipmentNotices as N

from .broadcasts import TEMPLATES
from .cloud_api import masked
from .models import BROADCAST_KINDS, BroadcastKind, InboundMessage, MessageKind, OutgoingMessage

logger = logging.getLogger(__name__)

# La persona detuvo los mensajes de marketing del negocio en los ajustes de WhatsApp.
STOPPED_MARKETING_CODE = "131050"

ACTION_BY_KIND = {MessageKind.SHIPMENT_NOTICE: N.WITHDRAWN, MessageKind.INVITATION: N.GRANTED}
# Respaldo si no se conoce el mensaje tocado (p. ej., un envío interrumpido que sí llegó).
ACTION_BY_LABEL = {
    TEMPLATES[BroadcastKind.SHIPMENT].button: N.WITHDRAWN,
    TEMPLATES[BroadcastKind.INVITATION].button: N.GRANTED,
    # Variante larga del botón de la invitación, por si es la que quedó en Meta.
    "Quiero recibir avisos de cargamento": N.GRANTED,
}
REPLIES = {
    N.GRANTED: (
        "Listo, te avisaremos cuando nos llegue un cargamento de pellets. "
        "Si quieres dejar de recibir estos avisos, toca el botón que viene en cada uno."
    ),
    N.WITHDRAWN: "Listo, ya no recibirás avisos de cargamentos. Te seguiremos avisando sobre tus pedidos.",
}


def action_for(message: dict) -> str | None:
    """Consentimiento que pide el toque de un botón de plantilla, o None si es otra cosa."""
    if message.get("type") != "button":
        return None
    touched = (message.get("context") or {}).get("id")
    kind = OutgoingMessage.objects.filter(wamid=touched).values_list("kind", flat=True).first() if touched else None
    if kind is not None:
        return ACTION_BY_KIND.get(kind)
    return ACTION_BY_LABEL.get(((message.get("button") or {}).get("text") or "").strip())


def apply_button(inbound: InboundMessage, status: str) -> None:
    """Aplica el toque al cliente que hoy tiene ese celular y, si cambió algo, le confirma."""
    if inbound.customer is None:
        return
    if set_shipment_notices(inbound.customer, status, ConsentSource.WHATSAPP_BUTTON, inbound.sent_at):
        logger.info("WhatsApp: %s cambió su suscripción a avisos: %s", masked(inbound.phone), status)
        OutgoingMessage.objects.create(kind=MessageKind.CONSENT_REPLY, phone=inbound.phone, text=REPLIES[status])


def withdraw_if_stopped(message: OutgoingMessage) -> None:
    """Meta informó que la persona ya no acepta marketing del negocio: queda dada de baja."""
    customer = message.customer
    if (
        message.kind in BROADCAST_KINDS
        and message.error_code == STOPPED_MARKETING_CODE
        and customer is not None
        and customer.phone == message.phone
    ):
        set_shipment_notices(customer, N.WITHDRAWN, ConsentSource.WHATSAPP_SETTINGS)
