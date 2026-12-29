"""Resumen del pedido que el cliente acepta o corrige (decisiones 7 y 8 del diseño
del change pedidos-por-whatsapp)."""

import re

from customers.models import Commune
from orders.models import Order

from .models import MessageKind, OutgoingMessage
from .notifications import hour, long_date
from .order_forms import clp, contact_url

# Límite de Meta para el texto de un mensaje con botones.
BODY_LIMIT = 1024
ACCEPT, CORRECT = "accept", "correct"
BUTTON_ID = re.compile(r"order:(\d{1,18}):(accept|correct):(\d{1,9})")


def buttons(order: Order) -> dict:
    options = ((ACCEPT, "Es correcto"), (CORRECT, "Corregir"))
    return {
        "type": "button",
        "action": {
            "buttons": [
                {"type": "reply", "reply": {"id": f"order:{order.pk}:{action}:{order.version}", "title": title}}
                for action, title in options
            ]
        },
    }


def bags(quantity: int) -> str:
    return f"{quantity:,} {'bolsa' if quantity == 1 else 'bolsas'}".replace(",", ".")


def summary_text(order: Order, notice: str = "") -> str:
    """El detalle del pedido. Si no cabe, las líneas van sin su monto y, de ser
    necesario, con el nombre del producto recortado."""
    lines = list(order.lines.select_related("product"))
    text = ""
    for with_amounts, width in ((True, None), (False, None), (False, 40), (False, 25), (False, 15)):
        text = _render(order, lines, notice, with_amounts, width)
        if len(text) <= BODY_LIMIT:
            return text
    return text[: BODY_LIMIT - 1] + "…"


def _render(order: Order, lines: list, notice: str, with_amounts: bool, width: int | None) -> str:
    details = []
    for line in lines:
        label = line.product.label
        if width is not None and len(label) > width:
            label = label[: width - 1] + "…"
        amount = f": {clp(line.quantity * line.unit_price)}" if with_amounts else ""
        details.append(f"• {bags(line.quantity)} de {label}{amount}")
    details.append(f"Despacho: {clp(order.delivery_fee)}")
    if order.adjustment:
        details.append(f"{'Descuento' if order.adjustment < 0 else 'Recargo'}: {clp(order.adjustment)}")
    total = sum(line.quantity * line.unit_price for line in lines) + order.delivery_fee + order.adjustment
    details.append(f"Total: {clp(total)}")

    delivery = "por acordar"
    if order.delivery_date:
        delivery = long_date(order.delivery_date)
        if order.window_from and order.window_to:
            delivery += f", de {hour(order.window_from)} a {hour(order.window_to)}"
    closing = "La entrega queda acordada cuando te confirmemos el pedido."
    if url := contact_url():
        closing += f" Si la dirección no es correcta, escríbenos aquí: {url}"
    return "\n\n".join(
        [
            f"{notice} Este es tu pedido #{order.pk}:".strip(),
            "\n".join(details),
            f"Entrega: {delivery}\nDirección: {order.address}, {Commune(order.commune).label}",
            closing,
        ]
    )


def queue_summary(order: Order, phone: str, notice: str = "") -> OutgoingMessage:
    return OutgoingMessage.objects.create(
        kind=MessageKind.ORDER_SUMMARY,
        order=order,
        phone=phone,
        text=summary_text(order, notice),
        interactive=buttons(order),
        params={"version": order.version},
    )
