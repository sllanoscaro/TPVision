"""Qué cambios de estado del pedido generan un aviso de WhatsApp y con qué datos
(decisiones 1 y 9 del diseño del change avisos-de-pedidos-whatsapp)."""

from datetime import date, time

from django.db.models import Sum

from orders.models import Order, OrderEvent, OrderEventKind, OrderStatus as S

from .models import MessageKind, OutgoingMessage

# Plantilla de Meta por estado de destino. Cancelado solo avisa desde Confirmado
# (ver `template_for`). Pendiente y Finalizado no avisan.
TEMPLATES = {
    S.CONFIRMED: "pedido_confirmado",
    S.OUT_FOR_DELIVERY: "pedido_en_reparto",
    S.DELIVERED: "pedido_entregado",
    S.RESCHEDULED: "pedido_reprogramado",
    S.CANCELLED: "pedido_cancelado",
}

# Variables con nombre de cada plantilla, en el orden del texto.
TEMPLATE_PARAMS = {
    "pedido_confirmado": ("nombre", "bolsas", "fecha", "hora_inicio", "hora_fin"),
    "pedido_en_reparto": ("nombre", "bolsas", "hora_inicio", "hora_fin"),
    "pedido_entregado": ("nombre", "bolsas"),
    "pedido_reprogramado": ("nombre", "bolsas"),
    "pedido_cancelado": ("nombre", "bolsas", "fecha"),
}

WEEKDAYS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
MONTHS = (
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
)


def template_for(from_status: str | None, to_status: str) -> str | None:
    if to_status == S.CANCELLED and from_status != S.CONFIRMED:
        return None
    return TEMPLATES.get(to_status)


def long_date(day: date) -> str:
    """"martes 23 de diciembre", sin depender del locale del sistema."""
    return f"{WEEKDAYS[day.weekday()]} {day.day} de {MONTHS[day.month - 1]}"


def hour(value: time) -> str:
    return value.strftime("%H:%M")


def bags_text(order: Order) -> str:
    total = order.lines.aggregate(total=Sum("quantity"))["total"] or 0
    number = f"{total:,}".replace(",", ".")
    return f"{number} {'bolsa' if total == 1 else 'bolsas'}"


def template_params(template: str, order: Order) -> dict[str, str]:
    values = {
        "nombre": lambda: order.customer.name,
        "bolsas": lambda: bags_text(order),
        "fecha": lambda: long_date(order.delivery_date),
        "hora_inicio": lambda: hour(order.window_from),
        "hora_fin": lambda: hour(order.window_to),
    }
    return {name: values[name]() for name in TEMPLATE_PARAMS[template]}


def on_order_event(event: OrderEvent) -> OutgoingMessage | None:
    """Crea el aviso del cambio de estado, si corresponde, en la misma transacción
    del pedido: si el cambio se revierte, el aviso desaparece con él."""
    if event.kind != OrderEventKind.STATUS_CHANGE:
        return None
    template = template_for(event.from_status, event.to_status)
    if template is None:
        return None
    order = event.order
    return OutgoingMessage.objects.create(
        kind=MessageKind.ORDER_STATUS,
        order=order,
        order_event=event,
        to_status=event.to_status,
        template=template,
        params=template_params(template, order),
    )
