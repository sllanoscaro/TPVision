"""Pedidos que hace el cliente: el envío del formulario web y los botones del resumen
que recibe por WhatsApp (decisiones 5 y 7 del diseño del change pedidos-por-whatsapp).

Nada de lo que llega se da por bueno: el formulario pudo abrirse hace horas y los
datos se validan otra vez.
"""

import logging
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
from .order_forms import can_order, contact_url, create_form, date_range, is_current, link_button, window_options
from .order_summary import ACCEPT, BUTTON_ID, queue_summary

logger = logging.getLogger(__name__)

MAX_BAGS = 999
MAX_PENDING = 3
OUTDATED_NOTICE = "Tu pedido cambió y el resumen anterior ya no vale."
UNKNOWN = "No pudimos procesar tu respuesta."

BAGS_PROBLEM = f"Escribe un número entero, hasta {MAX_BAGS} bolsas."
NO_BAGS_PROBLEM = "Indica cuántas bolsas quieres de al menos un producto."
DATE_PROBLEM = "Elige una fecha de entrega disponible."
WINDOW_PROBLEM = "Elige un horario de entrega."
CUSTOMER_PROBLEMS = {
    "name": "Escribe tu nombre.",
    "address": "Escribe tu dirección, con calle y número.",
    "commune": "Elige tu comuna.",
}


# --- Formulario web --------------------------------------------------------------


class InvalidForm(Exception):
    """Datos que no valen: un motivo por campo. El enlace sigue sirviendo."""

    def __init__(self, errors: dict):
        super().__init__("Formulario no válido")
        self.errors = errors


class FormClosed(Exception):
    """El enlace ya no sirve para esto: usado, vencido o de un pedido que cambió."""


class TooManyPending(Exception):
    """El cliente alcanzó el límite de pedidos Pendientes hechos por WhatsApp."""


@dataclass
class Answer:
    """Lo que venía en el formulario y los motivos de lo que no vale."""

    lines: list[services.LineInput] = field(default_factory=list)
    day: date | None = None
    window: tuple[time, time] | None = None
    errors: dict = field(default_factory=dict)

    def record(self) -> dict:
        """Lo pedido, para guardarlo. Solo datos ya validados."""
        start, end = self.window
        return {
            "quantities": {str(line["product"].pk): line["quantity"] for line in self.lines},
            "date": self.day.isoformat(),
            "window": f"{start:%H:%M}-{end:%H:%M}",
        }


def submit(form: OrderForm, data: dict) -> Order:
    """Crea o corrige el pedido y encola su resumen. `form` viene bloqueado, dentro de
    una transacción."""
    customer = Customer.objects.filter(phone=form.phone).first()
    if form.used_at is not None or form.expires_at <= timezone.now() or not can_order(form.phone, customer):
        raise FormClosed
    submitted = _correct if form.order_id is not None else _create
    order, form.data = submitted(form, customer, data)
    form.used_at = timezone.now()
    form.result = order
    form.save(update_fields=["used_at", "data", "result"])
    return order


def _bags(value) -> int | None:
    """Bolsas de un campo: 0 si quedó vacío, None si no es un número válido."""
    if value is None or value == "":
        return 0
    if isinstance(value, bool):
        return None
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
    quantities = data.get("quantities")
    # Las claves son ids de productos. Otra cosa no viene de la página.
    wanted = {
        int(key): _bags(value)
        for key, value in (quantities.items() if isinstance(quantities, dict) else ())
        if key.isascii() and key.isdigit() and len(key) <= 9
    }
    products = Product.objects.in_bulk(wanted)
    problems = {}
    for product_id, quantity in wanted.items():
        if quantity == 0:
            continue
        product = products.get(product_id)
        if product is None or not (product.is_active or product_id in in_order):
            name = product.label if product is not None else "Este producto"
            problems[str(product_id)] = [f"{name} ya no está disponible. Deja sus bolsas en 0."]
        elif quantity is None:
            problems[str(product_id)] = [BAGS_PROBLEM]
        else:
            answer.lines.append({"product": product, "quantity": quantity})
    if problems:
        answer.errors["quantities"] = problems
    elif not answer.lines:
        answer.errors["quantities"] = [NO_BAGS_PROBLEM]

    first, last = date_range()
    try:
        day = date.fromisoformat(str(data.get("date")))
    except ValueError:
        day = None
    if day is not None and first <= day <= last:
        answer.day = day
    else:
        answer.errors["date"] = [DATE_PROBLEM]

    window = data.get("window")
    if isinstance(window, str) and window in window_options(order):
        start, end = window.split("-")
        answer.window = (time.fromisoformat(start), time.fromisoformat(end))
    else:
        answer.errors["window"] = [WINDOW_PROBLEM]
    return answer


def _create(form: OrderForm, customer: Customer | None, data: dict) -> tuple[Order, dict]:
    answer = _read(form, data)
    registration = None
    if customer is None:
        registration = _read_customer(form.phone, data, answer)
    if answer.errors:
        raise InvalidForm(answer.errors)

    record = answer.record()
    if registration is not None:
        record |= {name: registration.validated_data[name] for name in CUSTOMER_PROBLEMS}
        record["notices"] = data.get("notices") is True
        customer, created = _register(form.phone, registration)
        if created and record["notices"]:
            set_shipment_notices(
                customer, ShipmentNotices.GRANTED, ConsentSource.WHATSAPP_FORM, timezone.now()
            )
    # Bloqueado: dos formularios a la vez no superan el límite.
    customer = Customer.objects.select_for_update().get(pk=customer.pk)
    if not customer.is_active:
        raise FormClosed
    pending = Order.objects.filter(customer=customer, source=OrderSource.WHATSAPP, status=OrderStatus.PENDING)
    if pending.count() >= MAX_PENDING:
        raise TooManyPending
    start, end = answer.window
    order = services.create_order(
        customer=customer,
        lines=answer.lines,
        delivery_date=answer.day,
        window_from=start,
        window_to=end,
        source=OrderSource.WHATSAPP,
    )
    logger.info("WhatsApp: pedido #%s de %s", order.pk, masked(form.phone))
    queue_summary(order, form.phone, "Recibimos tus datos.")
    return order, record


def _read_customer(phone: str, data: dict, answer: Answer) -> CustomerSerializer:
    """Valida los datos del cliente nuevo con las mismas reglas de la ficha."""
    values = {name: str(data.get(name) or "").strip() for name in CUSTOMER_PROBLEMS}
    serializer = CustomerSerializer(data={**values, "phone": phone, "location_pending": True})
    serializer.is_valid()
    for name, problem in CUSTOMER_PROBLEMS.items():
        if name in serializer.errors or (name == "commune" and values[name] not in Commune.values):
            answer.errors[name] = [problem]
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


def _correct(form: OrderForm, customer: Customer | None, data: dict) -> tuple[Order, dict]:
    # Se bloquea antes de comprobarlo: el administrador puede estar cambiándolo.
    form.order = Order.objects.select_for_update().get(pk=form.order_id)
    if not is_current(form, customer):
        raise FormClosed
    answer = _read(form, data)
    if answer.errors:
        raise InvalidForm(answer.errors)
    start, end = answer.window
    order = services.correct_by_customer(
        form.order_id,
        form.order_version,
        lines=answer.lines,
        delivery_date=answer.day,
        window_from=start,
        window_to=end,
    )
    changed = order.version != form.order_version
    queue_summary(order, form.phone, "Corregimos tu pedido." if changed else "Tu pedido sigue igual.")
    return order, answer.record()


def resend_outdated(form: OrderForm) -> None:
    """El pedido cambió mientras el cliente lo corregía: recibe el resumen vigente, una
    sola vez por versión."""
    if form.order_id is None or form.used_at is not None or form.expires_at <= timezone.now():
        return
    order = Order.objects.select_for_update().get(pk=form.order_id)
    changed = order.status == OrderStatus.PENDING and order.version != form.order_version
    if not changed or order.customer.phone != form.phone:
        return
    if not OutgoingMessage.objects.filter(
        kind=MessageKind.ORDER_SUMMARY, order=order, params__version=order.version
    ).exists():
        queue_summary(order, form.phone, OUTDATED_NOTICE)


# --- Botones del resumen --------------------------------------------------------------


def handle(inbound: InboundMessage, message: dict) -> bool:
    """Procesa el toque de un botón del resumen, en la transacción que guarda el
    mensaje entrante. Devuelve False si el mensaje es otra cosa."""
    interactive = message.get("interactive")
    if message.get("type") != "interactive" or not isinstance(interactive, dict):
        return False
    button = BUTTON_ID.fullmatch(str((interactive.get("button_reply") or {}).get("id") or ""))
    if button is None:
        return False
    _press(inbound, int(button[1]), button[2], int(button[3]))
    return True


def _reply(phone: str, text: str) -> None:
    OutgoingMessage.objects.create(kind=MessageKind.ORDER_REPLY, phone=phone, text=text)


def _refer(phone: str, reason: str) -> None:
    """Deriva al administrador."""
    url = contact_url()
    _reply(phone, f"{reason} Escríbenos aquí y te ayudamos: {url}" if url else reason)


def _own_order(inbound: InboundMessage, order_id: int) -> Order | None:
    """El pedido, bloqueado, si es del cliente que hoy tiene ese celular."""
    if inbound.customer is None:
        return None
    return Order.objects.select_for_update().filter(pk=order_id, customer=inbound.customer).first()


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
        _send_correction(inbound, order)
    else:
        _refer(inbound.phone, f"El pedido #{order.pk} ya no se puede cambiar por este medio.")


def _send_correction(inbound: InboundMessage, order: Order) -> None:
    """Un botón de respuesta no puede abrir un enlace: va en otro mensaje."""
    if not can_order(inbound.phone, inbound.customer):
        _refer(inbound.phone, "Por ahora no puedes corregirlo por este medio.")
        return
    text = f"Corrige tu pedido #{order.pk} en este formulario."
    if url := contact_url():
        text += f"\n\nSi necesitas ayuda, escríbenos aquí: {url}"
    OutgoingMessage.objects.create(
        kind=MessageKind.ORDER_FORM,
        phone=inbound.phone,
        text=text,
        interactive=link_button(create_form(inbound.phone, order)),
    )
