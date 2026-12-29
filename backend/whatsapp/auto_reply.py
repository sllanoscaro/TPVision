"""Respuesta automática a quien escribe al número del negocio: el contacto del
administrador y, si puede pedir por WhatsApp, el formulario (decisión 6 del diseño
de avisos-de-pedidos-whatsapp y decisión 9 de pedidos-por-whatsapp)."""

from datetime import timedelta

from django.db import connection
from django.utils import timezone

from customers.models import Customer

from .models import AutoReplyThrottle, DeliveryStatus, MessageKind, OutgoingMessage
from .order_forms import can_order, contact_url, create_form

AUTO_REPLY_EVERY = timedelta(hours=24)
AUTO_REPLY_TEXT = (
    "Hola, este número solo envía avisos automáticos. "
    "Para hacer un pedido o cualquier consulta, escríbenos aquí: {url}"
)
AUTO_REPLY_FORM_TEXT = (
    "Hola, este número solo envía avisos automáticos. Para hacer un pedido, toca el botón. "
    "Para cualquier otra consulta, escríbenos aquí: {url}"
)
FORM_FAILED_TEXT = "No pudimos enviarte el formulario."


def queue_auto_reply(phone: str, customer: Customer | None) -> OutgoingMessage | None:
    """Encola la respuesta si hay contacto configurado y el número no la recibió en
    las últimas 24 horas."""
    url = contact_url()
    if not url or not _reserve(phone):
        return None
    with_form = can_order(phone, customer)
    return OutgoingMessage.objects.create(
        kind=MessageKind.AUTO_REPLY,
        phone=phone,
        text=(AUTO_REPLY_FORM_TEXT if with_form else AUTO_REPLY_TEXT).format(url=url),
        interactive=create_form(phone, customer) if with_form else None,
    )


def _reserve(phone: str) -> bool:
    """Reserva el turno con un único INSERT ... ON CONFLICT atómico: dos mensajes
    simultáneos no dan dos respuestas. El límite no corre si después de la última
    respuesta le llegó un aviso de cargamento: quien lo contesta debe poder pedir."""
    now = timezone.now()
    table = AutoReplyThrottle._meta.db_table
    messages = OutgoingMessage._meta.db_table
    with connection.cursor() as cursor:
        cursor.execute(
            f"""
            INSERT INTO {table} (phone, last_sent_at) VALUES (%s, %s)
            ON CONFLICT (phone) DO UPDATE SET last_sent_at = EXCLUDED.last_sent_at
            WHERE {table}.last_sent_at <= %s OR EXISTS (
                SELECT 1 FROM {messages} notice
                WHERE notice.kind = %s AND notice.phone = {table}.phone
                  AND notice.sent_at > {table}.last_sent_at AND notice.status <> %s
            )
            RETURNING id
            """,
            [phone, now, now - AUTO_REPLY_EVERY, MessageKind.SHIPMENT_NOTICE, DeliveryStatus.FAILED],
        )
        return cursor.fetchone() is not None


def text_only(message: OutgoingMessage) -> tuple[str, str]:
    """(tipo, texto) que reemplaza a un mensaje cuyo formulario rechazó Meta."""
    url = contact_url()
    if message.kind == MessageKind.AUTO_REPLY:
        return MessageKind.AUTO_REPLY, AUTO_REPLY_TEXT.format(url=url) if url else ""
    help_text = f" Escríbenos aquí y te ayudamos: {url}" if url else ""
    return MessageKind.ORDER_REPLY, FORM_FAILED_TEXT + help_text
