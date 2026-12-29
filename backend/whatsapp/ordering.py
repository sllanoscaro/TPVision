"""Pedidos que hace el cliente desde WhatsApp: la respuesta del formulario y los
botones del resumen (decisiones 5 y 7 del diseño del change pedidos-por-whatsapp).

Todo corre en la transacción que guarda el mensaje entrante. Nada de lo que llega se
da por bueno: el formulario pudo abrirse hace días y los datos se validan otra vez.
"""

import logging
import uuid
from dataclasses import dataclass, field
from datetime import date, time

from django.db import IntegrityError, transaction
from django.utils import timezone

from customers.consent import set_shipment_notices
from customers.models import Commune, ConsentSource, Customer, ShipmentNotices
from customers.serializers import CustomerSerializer
from orders import services
from orders.models import Order, OrderSource, OrderStatus
from products.models import Product

from .cloud_api import masked
from .models import InboundMessage, MessageKind, OrderForm, OutgoingMessage
from .order_forms import EXPIRES_AFTER, Prefill, can_order, contact_url, date_range, fits, queue_form, window_options
from .order_summary import ACCEPT, BUTTON_ID, queue_summary

logger = logging.getLogger(__name__)

MAX_BAGS = 999
MAX_PENDING = 3
OUTDATED_NOTICE = "Tu pedido cambió y el resumen anterior ya no vale."
FORM_CLOSED_NOTICE = "Ese formulario ya no vale."
UNKNOWN = "No pudimos procesar tu respuesta."


# --- Entrada desde el webhook --------------------------------------------------


def handle(inbound: InboundMessage, message: dict) -> bool:
    """Procesa la respuesta de un formulario o el toque de un botón del resumen.
    Devuelve False si el mensaje es otra cosa."""
    interactive = message.get("interactive")
    if message.get("type") != "interactive" or not isinstance(interactive, dict):
        return False
    if interactive.get("type") == "nfm_reply":
        _receive_form(inbound)
        return True
    button = BUTTON_ID.fullmatch(str((interactive.get("button_reply") or {}).get("id") or ""))
    if button is None:
        return False
    _press(inbound, int(button[1]), button[2], int(button[3]))
    return True


# --- Respuestas ------------------------------------------------------------------


def _reply(phone: str, text: str) -> None:
    OutgoingMessage.objects.create(kind=MessageKind.ORDER_REPLY, phone=phone, text=text)


def contact_text(reason: str) -> str:
    url = contact_url()
    return f"{reason} Escríbenos aquí y te ayudamos: {url}" if url else reason


def _refer(phone: str, reason: str) -> None:
    """Deriva al administrador."""
    _reply(phone, contact_text(reason))


def _offer_form(
    inbound: InboundMessage,
    reason: str,
    invitation: str,
    *,
    prefill: Prefill | None = None,
    order: Order | None = None,
) -> None:
    """Explica qué pasó y envía otro formulario, o el contacto si ya no se puede pedir por WhatsApp."""
    if not can_order(inbound.phone, inbound.customer) or (order is not None and not fits(order)):
        _refer(inbound.phone, reason or "Por ahora no podemos atenderlo por este medio.")
        return
    text = f"{reason} {invitation}".strip()
    if url := contact_url():
        text += f"\n\nSi necesitas ayuda, escríbenos aquí: {url}"
    queue_form(inbound.phone, inbound.customer, text, order=order, prefill=prefill)


# --- Formulario --------------------------------------------------------------------


@dataclass
class Answer:
    """Lo que venía en el formulario: lo válido, y un motivo por cada dato que no lo es."""

    lines: list[services.LineInput] = field(default_factory=list)
    day: date | None = None
    window: tuple[time, time] | None = None
    prefill: Prefill = field(default_factory=Prefill)
    problems: list[str] = field(default_factory=list)


def _receive_form(inbound: InboundMessage) -> None:
    data = inbound.data or {}
    form = _find_form(data)
    if form is None or form.phone != inbound.phone:
        logger.warning("WhatsApp: formulario desconocido o de otro número, desde %s", masked(inbound.phone))
        _refer(inbound.phone, UNKNOWN)
        return
    if inbound.customer is not None and not inbound.customer.is_active:
        _refer(inbound.phone, UNKNOWN)
        return
    used, expired = form.used_at is not None, timezone.now() - form.created_at > EXPIRES_AFTER
    if not used:
        form.used_at = timezone.now()
        form.inbound = inbound
        form.save(update_fields=["used_at", "inbound"])
    if form.order is not None:
        _correct(inbound, form, data, closed=used or expired)
    elif used:
        _offer_form(inbound, "Ya recibimos ese formulario.", "Si quieres hacer otro pedido, usa este.")
    elif expired:
        _offer_form(inbound, "Ese formulario venció y no registramos el pedido.", "Haz tu pedido en este.")
    else:
        _create(inbound, form, data)


def _find_form(data: dict) -> OrderForm | None:
    try:
        token = uuid.UUID(str(data.get("token") or data.get("flow_token")))
    except ValueError:
        return None
    # Bloqueado: dos respuestas del mismo formulario se procesan de a una.
    return OrderForm.objects.select_for_update(of=("self",)).select_related("order").filter(token=token).first()


def _bags(value) -> int | None:
    """Bolsas de un campo: 0 si quedó vacío, None si no es un número válido."""
    if value is None or value == "":
        return 0
    if isinstance(value, bool):
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    text = str(value).strip()
    if not text:
        return 0
    if not (text.isascii() and text.isdigit()) or len(text) > 6:
        return None
    return int(text) if int(text) <= MAX_BAGS else None


def _read(form: OrderForm, data: dict) -> Answer:
    answer = Answer()
    order = form.order
    in_order = set(order.lines.values_list("product_id", flat=True)) if order is not None else set()
    products = Product.objects.in_bulk(form.products)
    invalid_quantity = False
    for position, product_id in enumerate(form.products, start=1):
        quantity = _bags(data.get(f"q{position}"))
        if quantity == 0:
            continue
        product = products.get(product_id)
        if product is None or not (product.is_active or product_id in in_order):
            answer.problems.append(f"{product.label if product else 'Un producto'} ya no está disponible.")
        elif quantity is None:
            invalid_quantity = True
        else:
            answer.lines.append({"product": product, "quantity": quantity})
            answer.prefill.quantities[product_id] = quantity
    if invalid_quantity:
        answer.problems.append(f"Las bolsas deben ser un número entero, hasta {MAX_BAGS} por producto.")
    if not answer.lines and not answer.problems:
        answer.problems.append("No indicaste cuántas bolsas quieres.")

    first, last = date_range()
    try:
        day = date.fromisoformat(str(data.get("date")))
    except ValueError:
        day = None
    if day is not None and first <= day <= last:
        answer.day = day
        answer.prefill.date = day.isoformat()
    else:
        answer.problems.append("La fecha de entrega ya no está disponible.")

    window = data.get("window")
    if isinstance(window, str) and window in window_options(order):
        start, end = window.split("-")
        answer.window = (time.fromisoformat(start), time.fromisoformat(end))
        answer.prefill.window = window
    else:
        answer.problems.append("Falta elegir un horario de entrega.")
    return answer


def _create(inbound: InboundMessage, form: OrderForm, data: dict) -> None:
    answer = _read(form, data)
    registration = None
    if inbound.customer is None:
        registration = _read_customer(inbound.phone, data, answer)
    if answer.problems:
        _explain(inbound, answer)
        return

    if registration is not None:
        inbound.customer, created = _register(inbound.phone, registration)
        inbound.save(update_fields=["customer"])
        if created and data.get("notices") in (True, "true"):
            set_shipment_notices(
                inbound.customer, ShipmentNotices.GRANTED, ConsentSource.WHATSAPP_FORM, inbound.sent_at
            )
        if not inbound.customer.is_active:
            _refer(inbound.phone, UNKNOWN)
            return
    # Bloqueado: dos formularios a la vez no superan el límite.
    customer = Customer.objects.select_for_update().get(pk=inbound.customer.pk)
    pending = Order.objects.filter(customer=customer, source=OrderSource.WHATSAPP, status=OrderStatus.PENDING)
    if pending.count() >= MAX_PENDING:
        _refer(inbound.phone, f"Ya tienes {MAX_PENDING} pedidos por confirmar, así que no registramos otro.")
        return
    start, end = answer.window
    order = services.create_order(
        customer=customer,
        lines=answer.lines,
        delivery_date=answer.day,
        window_from=start,
        window_to=end,
        source=OrderSource.WHATSAPP,
    )
    logger.info("WhatsApp: pedido #%s de %s", order.pk, masked(inbound.phone))
    queue_summary(order, inbound.phone, "Recibimos tus datos.")


def _explain(inbound: InboundMessage, answer: Answer, order: Order | None = None) -> None:
    what = "el cambio" if order is not None else "el pedido"
    _offer_form(
        inbound,
        f"No registramos {what}. {' '.join(answer.problems)}",
        "Revísalo en este formulario.",
        prefill=answer.prefill,
        order=order,
    )


CUSTOMER_PROBLEMS = {
    "name": "Revisa tu nombre.",
    "address": "Revisa tu dirección.",
    "commune": "Elige Temuco o Padre Las Casas.",
}


def _read_customer(phone: str, data: dict, answer: Answer) -> CustomerSerializer:
    """Valida los datos del cliente nuevo con las mismas reglas de la ficha."""
    values = {name: str(data.get(name) or "").strip() for name in CUSTOMER_PROBLEMS}
    serializer = CustomerSerializer(data={**values, "phone": phone, "location_pending": True})
    serializer.is_valid()
    for name, problem in CUSTOMER_PROBLEMS.items():
        if name in serializer.errors:
            answer.problems.append(problem)
        elif name != "commune" or values[name] in Commune.values:
            answer.prefill.customer[name] = values[name]
    return serializer


def _register(phone: str, serializer: CustomerSerializer) -> tuple[Customer, bool]:
    """Registra al cliente. Si otra solicitud lo registró entretanto, usa ese."""
    if serializer.is_valid():
        try:
            with transaction.atomic():
                return serializer.save(needs_review=True), True
        except IntegrityError:
            pass
    return Customer.objects.get(phone=phone), False


def _correct(inbound: InboundMessage, form: OrderForm, data: dict, *, closed: bool) -> None:
    order = _own_order(inbound, form.order_id)
    if order is None or order.status != OrderStatus.PENDING:
        _refer_closed(inbound, form.order_id)
    elif closed or order.version != form.order_version:
        queue_summary(order, inbound.phone, FORM_CLOSED_NOTICE if closed else OUTDATED_NOTICE)
    else:
        answer = _read(form, data)
        if answer.problems:
            _explain(inbound, answer, order)
            return
        start, end = answer.window
        order = services.correct_by_customer(
            order.pk,
            form.order_version,
            lines=answer.lines,
            delivery_date=answer.day,
            window_from=start,
            window_to=end,
        )
        changed = order.version != form.order_version
        queue_summary(order, inbound.phone, "Corregimos tu pedido." if changed else "Tu pedido sigue igual.")


# --- Botones del resumen --------------------------------------------------------------


def _own_order(inbound: InboundMessage, order_id: int) -> Order | None:
    """El pedido, bloqueado, si es del cliente que hoy tiene ese celular."""
    if inbound.customer is None:
        return None
    return Order.objects.select_for_update().filter(pk=order_id, customer=inbound.customer).first()


def _refer_closed(inbound: InboundMessage, order_id: int) -> None:
    _refer(inbound.phone, f"El pedido #{order_id} ya no se puede cambiar por este medio.")


def _press(inbound: InboundMessage, order_id: int, action: str, version: int) -> None:
    order = _own_order(inbound, order_id)
    if order is None:
        _refer(inbound.phone, UNKNOWN)
        return
    current = version == order.version
    pending = order.status == OrderStatus.PENDING
    if pending and not current:
        queue_summary(order, inbound.phone, OUTDATED_NOTICE)
    elif action == ACCEPT and current and order.status in (OrderStatus.PENDING, OrderStatus.CONFIRMED):
        if services.accept_by_customer(order.pk, version):
            thanks = f"Gracias, recibimos tu pedido #{order.pk}."
            if pending:
                thanks += " Te avisaremos por aquí cuando esté confirmado."
            _reply(inbound.phone, thanks)
    elif action != ACCEPT and pending:
        _offer_form(inbound, "", f"Corrige tu pedido #{order.pk} en este formulario.", order=order)
    else:
        _refer_closed(inbound, order.pk)
