"""Formulario web de pedido: a quién se le ofrece, su enlace personal y los datos que
muestra (decisiones 1 a 5, 9 y 10 del diseño del change pedidos-por-whatsapp)."""

import re
import uuid
from datetime import date, timedelta

from django.conf import settings
from django.utils import timezone

from customers.models import Customer
from orders.models import DeliverySettings, Order, OrderStatus
from products.models import Product

from .models import OrderForm, WhatsAppSettings

CHILEAN_MOBILE = re.compile(r"\+569\d{8}")
# Meta deja escribir sin plantilla hasta 24 horas después del último mensaje del
# cliente, y llenar la página no renueva ese plazo: el resumen debe salir antes.
EXPIRES_AFTER = timedelta(hours=23)
FIRST_DAY, LAST_DAY = 1, 30
WINDOWS = {
    "09:00-12:00": "09:00 a 12:00",
    "12:00-15:00": "12:00 a 15:00",
    "15:00-18:00": "15:00 a 18:00",
    "18:00-21:00": "18:00 a 21:00",
}

ORDER_CTA = "Hacer un pedido"
CORRECT_CTA = "Abrir formulario"


def clp(amount: int) -> str:
    sign = "-" if amount < 0 else ""
    return f"{sign}${abs(amount):,}".replace(",", ".")


def contact_url() -> str:
    """Enlace al WhatsApp del administrador, o vacío si no está configurado."""
    phone = WhatsAppSettings.load().admin_phone
    return f"https://wa.me/{phone.removeprefix('+')}" if phone else ""


def is_enabled() -> bool:
    """Con el emisor real, los pedidos se encienden con WHATSAPP_ORDERS_ENABLED."""
    return settings.WHATSAPP_SENDER != "cloud" or settings.WHATSAPP_ORDERS_ENABLED


def can_order(phone: str, customer: Customer | None) -> bool:
    return (
        is_enabled()
        and CHILEAN_MOBILE.fullmatch(phone) is not None
        and (customer is None or customer.is_active)
        and Product.objects.filter(is_active=True).exists()
    )


# --- Enlace ----------------------------------------------------------------------


def create_form(phone: str, order: Order | None = None) -> OrderForm:
    return OrderForm.objects.create(
        phone=phone,
        order=order,
        order_version=order.version if order is not None else None,
        expires_at=timezone.now() + EXPIRES_AFTER,
    )


def form_url(form: OrderForm) -> str:
    """El token va después de «#»: el navegador no lo envía al servidor con la página,
    así que no queda en sus registros ni llega a otros sitios."""
    return f"{settings.PUBLIC_URL}/pedir#{form.token}"


def link_button(form: OrderForm) -> dict:
    """Botón que abre el formulario en el navegador, con el formato de Meta."""
    return {
        "type": "cta_url",
        "action": {
            "name": "cta_url",
            "parameters": {
                "display_text": CORRECT_CTA if form.order_id is not None else ORDER_CTA,
                "url": form_url(form),
            },
        },
    }


def find_form(token: str, *, lock: bool = False) -> OrderForm | None:
    """El formulario de ese enlace, o None si no existe o los pedidos están apagados."""
    try:
        value = uuid.UUID(token)
    except ValueError:
        return None
    if not is_enabled():
        return None
    forms = OrderForm.objects.select_related("order")
    if lock:
        # Dos envíos del mismo enlace se procesan de a uno.
        forms = forms.select_for_update(of=("self",))
    return forms.filter(token=value).first()


def another_form(form: OrderForm) -> OrderForm:
    """Otro enlace para el mismo número, con el mismo vencimiento. Reutiliza el que
    haya quedado sin usar, para que repetir el toque no acumule enlaces."""
    pending = OrderForm.objects.filter(
        phone=form.phone, order=None, used_at=None, expires_at=form.expires_at
    ).first()
    return pending or OrderForm.objects.create(phone=form.phone, expires_at=form.expires_at)


# --- Fechas y franjas ------------------------------------------------------------------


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


# --- Lo que ve la página ----------------------------------------------------------------


def form_state(form: OrderForm) -> dict:
    """Situación del enlace y, si está vigente, los datos del formulario. Nunca incluye
    el nombre, el celular ni la dirección del cliente: el enlace se puede reenviar."""
    customer = Customer.objects.filter(phone=form.phone).first()
    state = {"contact_url": contact_url(), "correction": form.order_id is not None}
    allowed = can_order(form.phone, customer)
    expired = form.expires_at <= timezone.now()
    if form.used_at is not None:
        order = Order.objects.with_totals().filter(pk=form.result_id).first()
        return state | {
            "status": "used",
            "order": {"id": order.pk, "total": order.total} if order is not None else None,
            "can_order_again": allowed and not expired and form.order_id is None,
        }
    if expired:
        return state | {"status": "expired"}
    if not allowed:
        return state | {"status": "unavailable"}
    if form.order is not None and not is_current(form, customer):
        # Si sigue Pendiente, cambió después del resumen y todavía se puede corregir.
        changed = customer is not None and form.order.customer_id == customer.pk and (
            form.order.status == OrderStatus.PENDING
        )
        return state | {"status": "changed" if changed else "closed"}
    return state | {"status": "open", "form": _form_data(form, customer)}


def is_current(form: OrderForm, customer: Customer | None) -> bool:
    """Si el pedido que se corrige sigue siendo de ese celular, Pendiente y tal como el
    cliente lo vio."""
    order = form.order
    return (
        customer is not None
        and order.customer_id == customer.pk
        and order.status == OrderStatus.PENDING
        and order.version == form.order_version
    )


def _form_data(form: OrderForm, customer: Customer | None) -> dict:
    order = form.order
    first, last = date_range()
    # Primero los productos del pedido, que conservan su precio aunque ya no estén activos.
    lines = list(order.lines.select_related("product")) if order is not None else []
    shown = {line.product_id for line in lines}
    products = [(line.product, line.unit_price, line.quantity) for line in lines] + [
        (product, product.unit_price, None)
        for product in Product.objects.filter(is_active=True)
        if product.pk not in shown
    ]
    day = order.delivery_date if order is not None else None
    return {
        "order_id": order.pk if order is not None else None,
        "new_customer": customer is None,
        "products": [
            {"id": product.pk, "label": product.label, "unit_price": price, "quantity": quantity}
            for product, price, quantity in products
        ],
        "delivery_fee": order.delivery_fee if order is not None else DeliverySettings.load().delivery_fee,
        "adjustment": order.adjustment if order is not None else 0,
        "first_date": first.isoformat(),
        "last_date": last.isoformat(),
        "windows": [{"id": id, "title": title} for id, title in window_options(order).items()],
        "date": day.isoformat() if day is not None and first <= day <= last else "",
        "window": window_id(order) if order is not None else "",
    }
