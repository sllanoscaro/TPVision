"""Cola de salida: toma los mensajes listos, los envía y guarda el resultado
(decisiones 2 y 3 del diseño). La usa `manage.py whatsapp_worker`.

Cada mensaje se envía a lo más una vez: se marca SENDING antes de llamar a Meta,
y si el proceso se cae a mitad de camino queda fallido en vez de reenviarse.
"""

import logging
from datetime import timedelta

from django.db import transaction
from django.db.models import Exists, F, OuterRef
from django.utils import timezone

from .broadcasts import blocked
from .auto_reply import text_only
from .cloud_api import BUTTON_ERROR_CODES, SendResult, get_sender
from .models import BROADCAST_KINDS, DeliveryStatus as D, MessageKind, OutgoingMessage
from .subscriptions import withdraw_if_stopped

logger = logging.getLogger(__name__)

# Espera antes de cada reintento: 6 intentos en unas 4 horas y media.
RETRY_DELAYS = (
    timedelta(minutes=1),
    timedelta(minutes=5),
    timedelta(minutes=15),
    timedelta(hours=1),
    timedelta(hours=3),
)
MAX_ATTEMPTS = len(RETRY_DELAYS) + 1
BATCH_SIZE = 20
INTERRUPTED_REASON = "Se interrumpió el envío y no se sabe si llegó."


def recover_interrupted() -> int:
    """Al arrancar: lo que quedó en SENDING pudo haber llegado a Meta, así que no
    se reenvía (la Cloud API no ofrece una clave de idempotencia)."""
    count = OutgoingMessage.objects.filter(status=D.SENDING).update(
        status=D.FAILED, error_code="interrupted", error_reason=INTERRUPTED_REASON, updated_at=timezone.now()
    )
    if count:
        logger.warning("WhatsApp: %s mensajes interrumpidos quedaron fallidos", count)
    return count


def claim_batch(limit: int = BATCH_SIZE) -> list[OutgoingMessage]:
    """Toma los mensajes listos y los marca SENDING. Un aviso espera mientras otro
    anterior del mismo pedido siga pendiente, para respetar el orden."""
    earlier_pending = OutgoingMessage.objects.filter(
        order=OuterRef("order"), id__lt=OuterRef("id"), status__in=(D.PENDING, D.SENDING)
    )
    with transaction.atomic():
        batch = list(
            OutgoingMessage.objects.filter(status=D.PENDING, next_attempt_at__lte=timezone.now())
            .exclude(Exists(earlier_pending))
            .order_by("next_attempt_at", "id")
            .select_for_update(skip_locked=True, of=("self",))[:limit]
        )
        ids = [message.pk for message in batch]
        OutgoingMessage.objects.filter(pk__in=ids).update(
            status=D.SENDING, attempts=F("attempts") + 1, updated_at=timezone.now()
        )
    for message in batch:
        message.status = D.SENDING
        message.attempts += 1
    return batch


def deliver(message: OutgoingMessage, sender=None) -> SendResult:
    """Envía un mensaje ya tomado (SENDING) y guarda el resultado."""
    sender = sender or get_sender()
    if message.kind == MessageKind.ORDER_STATUS:
        # El celular vigente del cliente al momento de enviar.
        message.phone = message.order.customer.phone
        result = sender.send_template(message.phone, message.template, message.params)
    elif message.kind in BROADCAST_KINDS:
        if reason := blocked(message):
            result = SendResult(error_code=reason[0], reason=reason[1])
        else:
            message.phone = message.customer.phone
            result = sender.send_template(message.phone, message.template, message.params)
    elif message.interactive is not None:
        result = sender.send_interactive(message.phone, message.text, message.interactive)
    else:
        result = sender.send_text(message.phone, message.text)
    _save_result(message, result, simulated=sender.simulated)
    return result


def _save_result(message: OutgoingMessage, result: SendResult, *, simulated: bool) -> None:
    now = timezone.now()
    fields = {"phone": message.phone, "updated_at": now}
    if result.ok:
        fields |= {
            "status": D.SENT,
            "wamid": result.wamid,
            "sent_at": now,
            "simulated": simulated,
            "error_code": "",
            "error_reason": "",
        }
    elif result.transient and message.attempts < MAX_ATTEMPTS:
        fields |= {
            "status": D.PENDING,
            "next_attempt_at": now + RETRY_DELAYS[message.attempts - 1],
            "error_code": result.error_code,
            "error_reason": result.reason,
        }
    else:
        fields |= {"status": D.FAILED, "error_code": result.error_code, "error_reason": result.reason}
    with transaction.atomic():
        OutgoingMessage.objects.filter(pk=message.pk, status=D.SENDING).update(**fields)
        if fields["status"] == D.FAILED and result.error_code in BUTTON_ERROR_CODES:
            _replace_link_button(message)
    for name, value in fields.items():
        setattr(message, name, value)
    withdraw_if_stopped(message)


def _replace_link_button(message: OutgoingMessage) -> None:
    """Meta rechazó el botón del formulario: el cliente recibe el enlace en un texto.
    Como ese ya no lleva botón, el reemplazo ocurre una sola vez."""
    if (message.interactive or {}).get("type") != "cta_url":
        return
    kind, text = text_only(message)
    OutgoingMessage.objects.create(kind=kind, phone=message.phone, text=text)


def run_once(sender=None) -> int:
    """Una vuelta del worker: toma un lote y lo envía. Devuelve cuántos tomó."""
    batch = claim_batch()
    if batch:
        sender = sender or get_sender()
        for message in batch:
            deliver(message, sender)
    return len(batch)
