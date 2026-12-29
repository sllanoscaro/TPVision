"""Formularios de pedido que se envían a un cliente: qué datos llevan y a quién se
ofrecen (decisiones 1, 3, 4, 9 y 10 del diseño del change pedidos-por-whatsapp)."""

import json
import re
from dataclasses import dataclass, field
from datetime import date, timedelta

from django.conf import settings
from django.utils import timezone

from customers.models import Customer
from orders.models import DeliverySettings, Order
from products.models import Product

from .models import MessageKind, OrderForm, OutgoingMessage, WhatsAppSettings
from .order_flows import ENTRY_SCREEN, EXAMPLE_WINDOWS, SLOTS

CHILEAN_MOBILE = re.compile(r"\+569\d{8}")
EXPIRES_AFTER = timedelta(days=3)
FIRST_DAY, LAST_DAY = 1, 30
WINDOWS = {window["id"]: window["title"] for window in EXAMPLE_WINDOWS}

ORDER_CTA = "Hacer un pedido"
CORRECT_CTA = "Abrir formulario"


@dataclass
class Prefill:
    """Valores iniciales: los del pedido que se corrige, o lo que sí valía de una respuesta."""

    quantities: dict[int, int] = field(default_factory=dict)
    date: str = ""
    window: str = ""
    customer: dict[str, str] = field(default_factory=dict)


def clp(amount: int) -> str:
    sign = "-" if amount < 0 else ""
    return f"{sign}${abs(amount):,}".replace(",", ".")


def contact_url() -> str:
    """Enlace al WhatsApp del administrador, o vacío si no está configurado."""
    phone = WhatsAppSettings.load().admin_phone
    return f"https://wa.me/{phone.removeprefix('+')}" if phone else ""


def is_enabled() -> bool:
    """Con el emisor real, los formularios se encienden al configurar sus identificadores."""
    if settings.WHATSAPP_SENDER != "cloud":
        return True
    return bool(settings.WHATSAPP_ORDER_FLOW_ID and settings.WHATSAPP_NEW_CUSTOMER_FLOW_ID)


def can_order(phone: str, customer: Customer | None) -> bool:
    return (
        is_enabled()
        and CHILEAN_MOBILE.fullmatch(phone) is not None
        and (customer is None or customer.is_active)
        and Product.objects.filter(is_active=True).exists()
    )


def date_range() -> tuple[date, date]:
    """Primera y última fecha de entrega que se pueden pedir hoy, en hora de Chile."""
    today = timezone.localdate()
    return today + timedelta(days=FIRST_DAY), today + timedelta(days=LAST_DAY)


def window_id(order: Order) -> str:
    if not (order.window_from and order.window_to):
        return ""
    return f"{order.window_from:%H:%M}-{order.window_to:%H:%M}"


def window_options(order: Order | None) -> dict[str, str]:
    """Las franjas, más la del pedido que se corrige si es otra."""
    options = dict(WINDOWS)
    if order is not None and (current := window_id(order)):
        options.setdefault(current, current.replace("-", " a "))
    return dict(sorted(options.items()))


def fits(order: Order) -> bool:
    """El formulario tiene un número fijo de productos."""
    return order.lines.count() <= SLOTS


def order_prefill(order: Order) -> Prefill:
    first, last = date_range()
    day = order.delivery_date
    return Prefill(
        quantities=dict(order.lines.values_list("product_id", "quantity")),
        date=day.isoformat() if day and first <= day <= last else "",
        window=window_id(order),
    )


def _slots(order: Order | None) -> tuple[list[tuple[Product, int]], bool]:
    """Productos con su precio, por posición, y si quedaron activos sin mostrar.
    Primero los del pedido, que conservan su precio."""
    slots: list[tuple[Product, int]] = []
    if order is not None:
        slots = [(line.product, line.unit_price) for line in order.lines.select_related("product")]
    shown = {product.pk for product, _ in slots}
    active = [product for product in Product.objects.filter(is_active=True) if product.pk not in shown]
    room = max(SLOTS - len(slots), 0)
    return slots + [(product, product.unit_price) for product in active[:room]], len(active) > room


def _short(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def form_data(form: OrderForm, slots: list[tuple[Product, int]], more: bool, prefill: Prefill) -> dict:
    """Datos de la primera pantalla. Un texto no puede ir vacío, ni siquiera oculto."""
    order = form.order
    first, last = date_range()
    fee = order.delivery_fee if order is not None else DeliverySettings.load().delivery_fee
    data = {
        "token": str(form.token),
        "fee": f"Despacho: {clp(fee)}",
        "more_visible": more,
        "quantities": {
            f"q{n}": str(prefill.quantities[product.pk])
            for n, (product, _) in enumerate(slots, start=1)
            if prefill.quantities.get(product.pk)
        },
        "min_date": first.isoformat(),
        "max_date": last.isoformat(),
        "windows": [{"id": id, "title": title} for id, title in window_options(order).items()],
        "delivery": {
            name: value for name, value in (("date", prefill.date), ("window", prefill.window)) if value
        },
    }
    for n in range(1, SLOTS + 1):
        product, price = slots[n - 1] if n <= len(slots) else (None, 0)
        data[f"name{n}"] = _short(product.label, 80) if product else "-"
        data[f"price{n}"] = f"{clp(price)} por bolsa" if product else "-"
        data[f"visible{n}"] = product is not None
    return data


def create_form(
    phone: str, customer: Customer | None, *, order: Order | None = None, prefill: Prefill | None = None
) -> dict:
    """Registra un formulario para ese número y devuelve el contenido interactivo del mensaje."""
    prefill = prefill or (order_prefill(order) if order is not None else Prefill())
    slots, more = _slots(order)
    form = OrderForm.objects.create(
        phone=phone,
        order=order,
        order_version=order.version if order is not None else None,
        products=[product.pk for product, _ in slots],
    )
    data = form_data(form, slots, more, prefill)
    if customer is None:
        data["customer"] = {name: value for name, value in prefill.customer.items() if value}
    flow_id = settings.WHATSAPP_NEW_CUSTOMER_FLOW_ID if customer is None else settings.WHATSAPP_ORDER_FLOW_ID
    parameters = {
        "flow_message_version": "3",
        "flow_token": str(form.token),
        "flow_id": flow_id or "simulado",
        "flow_cta": CORRECT_CTA if order is not None else ORDER_CTA,
        "flow_action": "navigate",
        # Meta pide estos datos como un texto JSON, no como un objeto.
        "flow_action_payload": {"screen": ENTRY_SCREEN, "data": json.dumps(data, ensure_ascii=False)},
    }
    if settings.WHATSAPP_FLOW_MODE == "draft":
        parameters["mode"] = "draft"
    return {"type": "flow", "action": {"name": "flow", "parameters": parameters}}


def queue_form(
    phone: str,
    customer: Customer | None,
    text: str,
    *,
    order: Order | None = None,
    prefill: Prefill | None = None,
) -> OutgoingMessage:
    return OutgoingMessage.objects.create(
        kind=MessageKind.ORDER_FORM,
        phone=phone,
        text=text,
        interactive=create_form(phone, customer, order=order, prefill=prefill),
    )
