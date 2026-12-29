"""Mensajes de WhatsApp del número del negocio (ver design.md del change
avisos-de-pedidos-whatsapp).

`OutgoingMessage` es a la vez el registro que ve el administrador y la cola que
consume `manage.py whatsapp_worker`. `InboundMessage` guarda lo que escriben los
clientes; `AutoReplyThrottle` limita la respuesta automática a una cada 24 horas
por número. `OrderForm` recuerda qué se ofreció en cada formulario de pedido.
"""

import uuid

from django.db import models
from django.db.models import Q
from django.utils import timezone

from customers.models import Customer
from inventory.models import Shipment
from orders.models import Order, OrderEvent, OrderStatus


class MessageKind(models.TextChoices):
    ORDER_STATUS = "ORDER_STATUS", "Aviso de estado del pedido"
    AUTO_REPLY = "AUTO_REPLY", "Respuesta automática"
    SHIPMENT_NOTICE = "SHIPMENT_NOTICE", "Aviso de cargamento"
    INVITATION = "INVITATION", "Invitación a recibir avisos"
    CONSENT_REPLY = "CONSENT_REPLY", "Confirmación de suscripción o baja"
    ORDER_FORM = "ORDER_FORM", "Formulario de pedido"
    ORDER_SUMMARY = "ORDER_SUMMARY", "Resumen del pedido"
    ORDER_REPLY = "ORDER_REPLY", "Respuesta sobre un pedido"


# Mensajes de un envío masivo, con plantilla de marketing.
BROADCAST_KINDS = (MessageKind.SHIPMENT_NOTICE, MessageKind.INVITATION)
# Respuestas de texto libre a quien escribió o tocó un botón. Pueden llevar además
# un formulario o botones en `interactive`.
REPLY_KINDS = (
    MessageKind.AUTO_REPLY,
    MessageKind.CONSENT_REPLY,
    MessageKind.ORDER_FORM,
    MessageKind.ORDER_REPLY,
)


class DeliveryStatus(models.TextChoices):
    PENDING = "PENDING", "Pendiente"
    # Tomado por el worker y en camino a Meta. Se muestra como pendiente.
    SENDING = "SENDING", "Enviando"
    SENT = "SENT", "Enviado"
    DELIVERED = "DELIVERED", "Entregado"
    READ = "READ", "Leído"
    FAILED = "FAILED", "Fallido"


class BroadcastKind(models.TextChoices):
    SHIPMENT = "SHIPMENT", "Aviso de cargamento"
    INVITATION = "INVITATION", "Invitación a recibir avisos"


class Broadcast(models.Model):
    """Envío a varios clientes a la vez. Cada destinatario es un `OutgoingMessage`."""

    kind = models.CharField(max_length=20, choices=BroadcastKind.choices)
    shipment = models.ForeignKey(
        Shipment, on_delete=models.PROTECT, null=True, blank=True, related_name="broadcasts"
    )
    # Filtros con los que el administrador acotó los destinatarios.
    filters = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(kind=BroadcastKind.SHIPMENT, shipment__isnull=False)
                | Q(kind=BroadcastKind.INVITATION, shipment__isnull=True),
                name="broadcast_kind_fields",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.get_kind_display()} #{self.pk}"


class OutgoingMessage(models.Model):
    kind = models.CharField(max_length=20, choices=MessageKind.choices)
    # Solo avisos y resúmenes de un pedido. Los avisos llevan además el cambio de
    # estado que los originó: la relación 1:1 impide dos avisos por el mismo cambio.
    order = models.ForeignKey(
        Order, on_delete=models.CASCADE, null=True, blank=True, related_name="whatsapp_messages"
    )
    order_event = models.OneToOneField(
        OrderEvent, on_delete=models.CASCADE, null=True, blank=True, related_name="whatsapp_message"
    )
    to_status = models.CharField(max_length=20, choices=OrderStatus.choices, blank=True)
    # Solo envíos masivos. Si se elimina el cliente, el mensaje sigue contando.
    broadcast = models.ForeignKey(
        Broadcast, on_delete=models.CASCADE, null=True, blank=True, related_name="messages"
    )
    customer = models.ForeignKey(
        Customer, on_delete=models.SET_NULL, null=True, blank=True, related_name="broadcast_messages"
    )
    template = models.CharField(max_length=100, blank=True)
    # Variables con nombre de la plantilla, fijadas al crear el aviso. En un resumen,
    # la versión del pedido que muestra.
    params = models.JSONField(default=dict, blank=True)
    # Solo respuestas: el texto libre.
    text = models.TextField(blank=True)
    # Botones o formulario que acompañan al texto, con el formato de Meta y sin el cuerpo.
    interactive = models.JSONField(null=True, blank=True)
    # Destinatario +569XXXXXXXX. En los avisos se toma del cliente justo antes de
    # enviar; en las respuestas, es quien escribió.
    phone = models.CharField(max_length=20, blank=True)

    status = models.CharField(max_length=10, choices=DeliveryStatus.choices, default=DeliveryStatus.PENDING)
    attempts = models.PositiveSmallIntegerField(default=0)
    next_attempt_at = models.DateTimeField(default=timezone.now)
    wamid = models.CharField(max_length=200, null=True, blank=True, unique=True)
    simulated = models.BooleanField(default=False)
    error_code = models.CharField(max_length=20, blank=True)
    error_reason = models.CharField(max_length=300, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [
            models.Index(
                fields=["next_attempt_at"],
                condition=Q(status="PENDING"),
                name="outgoing_ready_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(kind__in=MessageKind.values), name="outgoing_kind_valid"),
            models.CheckConstraint(condition=Q(status__in=DeliveryStatus.values), name="outgoing_status_valid"),
            models.CheckConstraint(
                condition=(
                    Q(
                        kind=MessageKind.ORDER_STATUS,
                        order__isnull=False,
                        order_event__isnull=False,
                        broadcast__isnull=True,
                    )
                    & ~Q(template="")
                )
                | (
                    Q(
                        kind__in=BROADCAST_KINDS,
                        order__isnull=True,
                        order_event__isnull=True,
                        broadcast__isnull=False,
                    )
                    & ~Q(template="")
                )
                | (
                    Q(
                        kind__in=REPLY_KINDS,
                        order__isnull=True,
                        order_event__isnull=True,
                        broadcast__isnull=True,
                    )
                    & ~Q(text="")
                    & ~Q(phone="")
                )
                | (
                    Q(
                        kind=MessageKind.ORDER_SUMMARY,
                        order__isnull=False,
                        order_event__isnull=True,
                        broadcast__isnull=True,
                        interactive__isnull=False,
                    )
                    & ~Q(text="")
                    & ~Q(phone="")
                ),
                name="outgoing_kind_fields",
            ),
            models.CheckConstraint(
                condition=~Q(kind=MessageKind.ORDER_FORM) | Q(interactive__isnull=False),
                name="outgoing_form_interactive",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.get_kind_display()} #{self.pk} ({self.status})"


class InboundMessage(models.Model):
    # Identificador de Meta: Meta puede entregar el mismo evento más de una vez.
    wamid = models.CharField(max_length=200, unique=True)
    phone = models.CharField(max_length=20)
    customer = models.ForeignKey(
        "customers.Customer", on_delete=models.SET_NULL, null=True, blank=True, related_name="whatsapp_messages"
    )
    # Tipo según Meta: text, image, audio, sticker, location, etc.
    type = models.CharField(max_length=30)
    text = models.TextField(blank=True)
    # Respuesta de un formulario: los datos tal como los envió el cliente.
    data = models.JSONField(null=True, blank=True)
    sent_at = models.DateTimeField()
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["sent_at", "id"]

    def __str__(self) -> str:
        return f"Mensaje de {self.phone} ({self.type})"


class OrderForm(models.Model):
    """Un formulario de pedido enviado a un número. Vale para una sola respuesta."""

    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    phone = models.CharField(max_length=20)
    # Solo en una corrección: el pedido y la versión que el cliente estaba viendo.
    order = models.ForeignKey(Order, on_delete=models.CASCADE, null=True, blank=True, related_name="whatsapp_forms")
    order_version = models.PositiveIntegerField(null=True, blank=True)
    # Ids de los productos, en el orden en que se mostraron: la respuesta trae posiciones.
    products = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)
    used_at = models.DateTimeField(null=True, blank=True)
    inbound = models.OneToOneField(
        InboundMessage, on_delete=models.SET_NULL, null=True, blank=True, related_name="order_form"
    )

    class Meta:
        ordering = ["created_at", "id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(order__isnull=True, order_version__isnull=True)
                | Q(order__isnull=False, order_version__isnull=False),
                name="order_form_version",
            ),
        ]

    def __str__(self) -> str:
        return f"Formulario para {self.phone}"


class AutoReplyThrottle(models.Model):
    """Última respuesta automática por número: a lo más una cada 24 horas."""

    phone = models.CharField(max_length=20, unique=True)
    last_sent_at = models.DateTimeField()


class WhatsAppSettings(models.Model):
    """Fila única (pk=1) con el contacto que entrega la respuesta automática."""

    # +569XXXXXXXX, o vacío: sin contacto no se responde.
    admin_phone = models.CharField("celular de contacto", max_length=12, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(pk=1), name="whatsapp_settings_single_row"),
        ]

    @classmethod
    def load(cls) -> "WhatsAppSettings":
        settings, _ = cls.objects.get_or_create(pk=1)
        return settings
