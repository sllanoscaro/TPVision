"""Reglas de negocio de los pedidos: creación, transiciones, pago y edición.

Cada operación corre en una transacción con el pedido bloqueado
(`select_for_update`), así dos solicitudes simultáneas no se saltan una regla.

- `OrderValidationError` (400): datos inválidos, con errores por campo.
- `OrderConflict` (409): la operación no está permitida en el estado actual.
  `insufficient_stock` agrega en `extra` los faltantes por producto.

Al confirmar un pedido Pendiente, al subir bolsas de uno Confirmado y al
agregar bolsas en reparto se verifica el stock disponible (`_check_stock`).
"""

from collections.abc import Iterable
from datetime import date, time
from typing import TypedDict

from django.db import transaction
from django.utils import timezone

from customers.models import Customer
from geo import location as geo_location
from inventory.stock import levels
from products.models import Product

from .models import DeliverySettings, Order, OrderEvent, OrderEventKind, OrderLine, OrderSource, OrderStatus
from .signals import order_changed

S = OrderStatus

TRANSITIONS: dict[str, tuple[str, ...]] = {
    # La primera transición de cada estado es la siguiente "natural" (acción primaria).
    S.PENDING: (S.CONFIRMED, S.CANCELLED),
    S.CONFIRMED: (S.OUT_FOR_DELIVERY, S.CANCELLED),
    S.OUT_FOR_DELIVERY: (S.DELIVERED, S.RESCHEDULED),
    S.RESCHEDULED: (S.CONFIRMED,),
    S.DELIVERED: (),  # pasa sola a Finalizado cuando además está pagado
    S.FINALIZED: (),
    S.CANCELLED: (),
}

DELIVERY_FIELDS = ("delivery_date", "window_from", "window_to")
SCALAR_FIELDS = ("address", "commune", *DELIVERY_FIELDS, "delivery_fee", "adjustment")
# "add_bags": durante el reparto solo se agregan líneas o se aumentan cantidades.
ADD_BAGS = "add_bags"
EDITABLE_FIELDS: dict[str, tuple[str, ...]] = {
    S.PENDING: ("lines", *SCALAR_FIELDS),
    S.CONFIRMED: ("lines", *SCALAR_FIELDS),
    S.OUT_FOR_DELIVERY: (ADD_BAGS,),
    S.RESCHEDULED: DELIVERY_FIELDS,
}

NO_LINES = "Agrega al menos un producto."
NEGATIVE_TOTAL = "El total no puede ser negativo: revisa el ajuste."
INCOMPLETE_WINDOW = "Ingresa la hora de inicio y la de término de la franja."
INVALID_WINDOW = "La franja no es válida: la hora de inicio debe ser anterior a la de término."
INVALID_QUANTITY = "La cantidad debe ser un número entero de bolsas mayor que cero."
ADDRESS_FIELDS = ("address", "commune")


class LineInput(TypedDict):
    product: Product
    quantity: int


class OrderValidationError(Exception):
    def __init__(self, errors: dict[str, list[str]]):
        super().__init__(errors)
        self.errors = errors


class OrderConflict(Exception):
    def __init__(self, message: str, code: str, extra: dict | None = None):
        super().__init__(message)
        self.message = message
        self.code = code
        # Datos adicionales para la respuesta 409 (p. ej. `shortages`).
        self.extra = extra or {}


class Shortage(TypedDict):
    product_id: int
    product: str
    requested: int
    available: int
    missing: int


def allowed_transitions(status: str) -> list[str]:
    return list(TRANSITIONS[status])


def editable_fields(status: str) -> list[str]:
    return list(EDITABLE_FIELDS.get(status, ()))


def status_label(status: str) -> str:
    return S(status).label


# --- Validaciones compartidas ----------------------------------------------


def _add(errors: dict[str, list[str]], field: str, message: str) -> None:
    errors.setdefault(field, []).append(message)


def _validate_window(errors, start: time | None, end: time | None) -> None:
    if (start is None) != (end is None):
        _add(errors, "window_from" if start is None else "window_to", INCOMPLETE_WINDOW)
    elif start is not None and start >= end:
        _add(errors, "window_to", INVALID_WINDOW)


def _validate_lines(errors, lines: list[LineInput], existing_products: Iterable[int] = ()) -> None:
    """Al menos una línea, sin productos repetidos y con cantidades válidas.

    Los productos nuevos en el pedido deben estar activos; uno ya presente en
    el pedido se conserva aunque se haya desactivado después.
    """
    existing = set(existing_products)
    if not lines:
        _add(errors, "lines", NO_LINES)
        return
    seen: set[int] = set()
    for line in lines:
        product, quantity = line["product"], line["quantity"]
        if product.pk in seen:
            _add(
                errors,
                "lines",
                f"{product.label} ya está en el pedido: modifica la cantidad de esa línea.",
            )
        seen.add(product.pk)
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity < 1:
            _add(errors, "lines", INVALID_QUANTITY)
        if product.pk not in existing and not product.is_active:
            _add(errors, "lines", f"{product.label} está desactivado: elige otro producto.")


def _validate_total(errors, subtotal: int, delivery_fee: int, adjustment: int) -> None:
    if delivery_fee < 0:
        _add(errors, "delivery_fee", "El cargo por despacho no puede ser negativo.")
    elif subtotal + delivery_fee + adjustment < 0:
        _add(errors, "adjustment", NEGATIVE_TOTAL)


def _resolve_location(
    errors, *, token: str | None, pending: bool, address: str, commune: str
) -> dict | None:
    """Campos de ubicación de una dirección nueva o corregida.

    Con `token`, la ubicación confirmada en la previsualización (debe ser de
    esta misma dirección y comuna); con `pending`, ubicación pendiente. Sin
    ninguno de los dos, un error en `location_token`.
    """
    if token:
        try:
            return geo_location.read_token(token, address=address, commune=commune).fields()
        except geo_location.InvalidLocationToken as exc:
            _add(errors, "location_token", exc.message)
            return None
    if pending:
        return dict(geo_location.PENDING_FIELDS)
    _add(errors, "location_token", geo_location.REQUIRED)
    return None


def _record_status(order: Order, from_status: str | None, to_status: str) -> None:
    OrderEvent.objects.create(
        order=order, kind=OrderEventKind.STATUS_CHANGE, from_status=from_status, to_status=to_status
    )


def _change_status(order: Order, to_status: str, extra_fields: Iterable[str] = ()) -> None:
    from_status = order.status
    order.status = to_status
    order.save(update_fields=["status", *extra_fields])
    _record_status(order, from_status, to_status)


def _finalize_if_done(order: Order) -> None:
    """Entregado y pagado pasa solo a Finalizado, sin importar qué ocurrió primero."""
    if order.status == S.DELIVERED and order.is_paid:
        _change_status(order, S.FINALIZED)


def _emit(order: Order, fields: Iterable[str]) -> None:
    """Avisa a otras apps (orders.signals) dentro de la transacción del pedido."""
    order_changed.send(sender=Order, order=order, fields=frozenset(fields))


def _lock(order_id: int) -> Order:
    return Order.objects.select_for_update().get(pk=order_id)


# --- Stock -------------------------------------------------------------------


def _bags(n: int) -> str:
    return f"{n} bolsa" if n == 1 else f"{n} bolsas"


def _join(items: list[str]) -> str:
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} y {items[-1]}"


def missing_bags(increase: int, available: int) -> int:
    """Bolsas que faltan para cubrir `increase` con `available`.

    Solo cuentan las de esta operación: si el disponible ya era negativo, las
    que faltaban antes no se suman otra vez.
    """
    return min(increase, max(0, increase - available))


def _check_stock(order: Order, increases: dict[int, int], allow_shortage: bool, action: str) -> list[Shortage]:
    """Verifica el disponible de los productos cuyas bolsas comprometidas o
    salidas aumentan (`{product_id: bolsas}`), con el pedido en su estado actual.

    Bloquea las filas de esos productos (después del pedido, ordenadas por
    `pk`) para que dos operaciones simultáneas no reserven las mismas bolsas.
    Sin `allow_shortage`, un faltante lanza 409 `insufficient_stock`; con él,
    devuelve los faltantes para registrarlos en el historial.
    """
    increases = {pid: bags for pid, bags in increases.items() if bags > 0}
    if not increases:
        return []
    products = Product.objects.select_for_update().filter(pk__in=list(increases)).order_by("pk")
    labels = {product.pk: product.label for product in products}
    current = levels(increases)
    shortages: list[Shortage] = []
    for pid in sorted(increases):
        available = current[pid].available
        missing = missing_bags(increases[pid], available)
        if missing:
            shortages.append(
                Shortage(
                    product_id=pid,
                    product=labels[pid],
                    requested=increases[pid],
                    available=available,
                    missing=missing,
                )
            )
    if shortages and not allow_shortage:
        verb = "confirmar" if action == "confirm" else "guardar el cambio"
        detail = _join([f"{_bags(item['missing'])} de {item['product']}" for item in shortages])
        one_bag = len(shortages) == 1 and shortages[0]["missing"] == 1
        raise OrderConflict(
            f"No hay stock suficiente para {verb}: {'falta' if one_bag else 'faltan'} {detail}.",
            "insufficient_stock",
            {"shortages": shortages},
        )
    return shortages


def _record_shortage(order: Order, action: str, shortages: list[Shortage]) -> None:
    if shortages:
        OrderEvent.objects.create(
            order=order,
            kind=OrderEventKind.STOCK_SHORTAGE,
            detail={"action": action, "shortages": shortages},
        )


# --- Creación --------------------------------------------------------------


def create_order(
    *,
    customer: Customer | None,
    lines: list[LineInput],
    address: str | None = None,
    commune: str | None = None,
    delivery_date: date | None = None,
    window_from: time | None = None,
    window_to: time | None = None,
    delivery_fee: int | None = None,
    adjustment: int = 0,
    location_token: str | None = None,
    location_pending: bool = False,
    source: str = OrderSource.ADMIN,
) -> Order:
    """Crea un pedido Pendiente.

    Copia la dirección, la comuna y la ubicación del cliente (salvo que se
    indique otra dirección, que se ubica con `location_token` o queda con
    `location_pending`), el precio vigente de cada producto y el cargo por
    despacho configurado (salvo que se indique otro). No consulta a Google.
    """
    errors: dict[str, list[str]] = {}
    if customer is None:
        _add(errors, "customer", "Elige un cliente.")
    elif not customer.is_active:
        _add(errors, "customer", "El cliente está desactivado: reactívalo o elige otro.")
    _validate_lines(errors, lines)
    _validate_window(errors, window_from, window_to)
    if delivery_fee is None:
        delivery_fee = DeliverySettings.load().delivery_fee
    subtotal = sum(line["quantity"] * line["product"].unit_price for line in lines)
    _validate_total(errors, subtotal, delivery_fee, adjustment)
    location: dict | None = None
    if customer is not None:
        address = (address or customer.address).strip()
        commune = commune or customer.commune
        if location_token or (address, commune) != (customer.address, customer.commune):
            location = _resolve_location(
                errors, token=location_token, pending=location_pending, address=address, commune=commune
            )
        else:
            location = customer.location_values()
    if errors:
        raise OrderValidationError(errors)

    with transaction.atomic():
        order = Order.objects.create(
            customer=customer,
            address=address,
            commune=commune,
            **location,
            delivery_date=delivery_date,
            window_from=window_from,
            window_to=window_to,
            delivery_fee=delivery_fee,
            adjustment=adjustment,
            source=source,
        )
        OrderLine.objects.bulk_create(
            OrderLine(
                order=order,
                product=line["product"],
                quantity=line["quantity"],
                unit_price=line["product"].unit_price,
            )
            for line in lines
        )
        _record_status(order, None, S.PENDING)
    return order


# --- Transiciones y pago ---------------------------------------------------


def transition(order_id: int, to_status: str, *, allow_shortage: bool = False) -> Order:
    """Cambia el estado del pedido. Al confirmar un pedido Pendiente reserva sus
    bolsas y verifica el stock; `allow_shortage` acepta confirmar con faltantes.
    Volver a Confirmado desde Reprogramado e iniciar el reparto no verifican:
    esas bolsas ya estaban comprometidas."""
    with transaction.atomic():
        order = _lock(order_id)
        if to_status not in TRANSITIONS[order.status]:
            if not TRANSITIONS[order.status]:
                message = (
                    f"La transición no está permitida: el pedido está "
                    f"{status_label(order.status)} y ya no cambia de estado."
                )
            else:
                message = (
                    f"La transición no está permitida: no se puede pasar de "
                    f"{status_label(order.status)} a {status_label(to_status)}."
                )
            raise OrderConflict(message, "transition_not_allowed")

        extra_fields: list[str] = []
        if to_status == S.CONFIRMED and not all(getattr(order, f) for f in DELIVERY_FIELDS):
            raise OrderConflict(
                "Falta acordar la entrega: ingresa la fecha y la franja horaria antes de confirmar.",
                "delivery_required",
            )
        if to_status == S.CANCELLED and order.is_paid:
            raise OrderConflict(
                "El pedido está pagado: primero desmarca el pago para cancelarlo.", "paid"
            )
        if to_status == S.DELIVERED:
            order.delivered_at = timezone.now()
            extra_fields.append("delivered_at")
        shortages: list[Shortage] = []
        if order.status == S.PENDING and to_status == S.CONFIRMED:
            increases = dict(order.lines.values_list("product_id", "quantity"))
            shortages = _check_stock(order, increases, allow_shortage, "confirm")

        _change_status(order, to_status, extra_fields)
        _record_shortage(order, "confirm", shortages)
        _finalize_if_done(order)
        _emit(order, ["status", *extra_fields])
    return order


def set_paid(order_id: int, is_paid: bool) -> Order:
    with transaction.atomic():
        order = _lock(order_id)
        if order.status in (S.CANCELLED, S.FINALIZED):
            raise OrderConflict(
                f"El pedido está {status_label(order.status)}: su pago ya no se puede cambiar.",
                "payment_locked",
            )
        if order.is_paid == is_paid:
            return order
        order.is_paid = is_paid
        order.save(update_fields=["is_paid"])
        previous_status = order.status
        _finalize_if_done(order)
        _emit(order, ["is_paid", *(["status"] if order.status != previous_status else [])])
    return order


# --- Edición ---------------------------------------------------------------


def update_order(
    order_id: int,
    changes: dict,
    *,
    location_token: str | None = None,
    location_pending: bool = False,
    update_customer_address: bool = False,
    allow_shortage: bool = False,
) -> Order:
    """Edita el pedido según su estado.

    - Pendiente y Confirmado: líneas, dirección, comuna, entrega, cargo y ajuste.
      Una dirección o comuna nueva exige `location_token` (previsualización
      confirmada) o `location_pending`. Un token también corrige la ubicación
      sin cambiar el texto. Con `update_customer_address`, el cliente toma la
      misma dirección, comuna y ubicación; sus demás pedidos no cambian.
    - En reparto: solo agregar líneas o aumentar cantidades (queda en el historial).
    - Reprogramado: solo fecha y franja.
    - Desde Entregado: nada.

    Un campo enviado con el mismo valor que ya tiene no cuenta como cambio.

    En Confirmado y En reparto, las bolsas que suben por producto verifican el
    stock; `allow_shortage` acepta guardar con faltantes.

    Cambiar las líneas o cualquier otro campo sube la versión del pedido: lo que
    el cliente aceptó antes ya no es el pedido vigente. Corregir solo la ubicación no.
    """
    with transaction.atomic():
        order = _lock(order_id)
        current = {line.product_id: line for line in order.lines.select_related("product")}
        new_lines: list[LineInput] | None = changes.get("lines")
        if isinstance(changes.get("address"), str):
            changes = {**changes, "address": changes["address"].strip()}
        changed = {
            field
            for field in SCALAR_FIELDS
            if field in changes and changes[field] != getattr(order, field)
        }
        lines_changed = new_lines is not None and (
            {line["product"].pk: line["quantity"] for line in new_lines}
            != {pid: line.quantity for pid, line in current.items()}
        )
        relocating = bool(location_token) or bool(changed & set(ADDRESS_FIELDS))
        # Corregir la ubicación cuenta como cambiar la dirección.
        _check_editable(
            order, changed | ({"address"} if relocating else set()), lines_changed, current, new_lines
        )
        if not changed and not lines_changed and not relocating:
            return order

        values = {field: changes.get(field, getattr(order, field)) for field in SCALAR_FIELDS}
        errors: dict[str, list[str]] = {}
        _validate_window(errors, values["window_from"], values["window_to"])
        if order.status == S.CONFIRMED:
            for field in DELIVERY_FIELDS:
                if values[field] is None:
                    _add(errors, field, "Un pedido confirmado necesita fecha y franja de entrega.")
        lines = new_lines if new_lines is not None else [
            {"product": line.product, "quantity": line.quantity} for line in current.values()
        ]
        if new_lines is not None:
            _validate_lines(errors, new_lines, existing_products=current)
        subtotal = sum(
            line["quantity"]
            * (current[line["product"].pk].unit_price if line["product"].pk in current else line["product"].unit_price)
            for line in lines
        )
        _validate_total(errors, subtotal, values["delivery_fee"], values["adjustment"])
        location = None
        if relocating:
            location = _resolve_location(
                errors,
                token=location_token,
                pending=location_pending,
                address=values["address"],
                commune=values["commune"],
            )
        if errors:
            raise OrderValidationError(errors)
        shortages: list[Shortage] = []
        if lines_changed and order.status in (S.CONFIRMED, S.OUT_FOR_DELIVERY):
            before = {pid: line.quantity for pid, line in current.items()}
            increases = {
                line["product"].pk: line["quantity"] - before.get(line["product"].pk, 0) for line in new_lines
            }
            shortages = _check_stock(order, increases, allow_shortage, "edit")

        for field in changed:
            setattr(order, field, values[field])
        saved = set(changed)
        if location is not None:
            for field, value in location.items():
                setattr(order, field, value)
            saved |= set(location)
            if update_customer_address:
                _copy_address_to_customer(order)
        update_fields = sorted(saved)
        if changed or lines_changed:
            order.version += 1
            update_fields.append("version")
        if update_fields:
            order.save(update_fields=update_fields)
        if lines_changed:
            added = _replace_lines(order, current, new_lines)
            if order.status == S.OUT_FOR_DELIVERY and added:
                OrderEvent.objects.create(
                    order=order,
                    kind=OrderEventKind.BAGS_ADDED,
                    detail={"lines": added, "bags": sum(item["added"] for item in added)},
                )
            _record_shortage(order, "edit", shortages)
        _emit(order, saved | ({"lines"} if lines_changed else set()))
    return order


# --- Aceptación y corrección del cliente (WhatsApp) --------------------------


def accept_by_customer(order_id: int, version: int) -> bool:
    """El cliente aceptó el resumen de esa versión. Devuelve si es una aceptación nueva.

    Solo vale la versión vigente de un pedido Pendiente o Confirmado, y no cambia su estado.
    """
    with transaction.atomic():
        order = _lock(order_id)
        if order.status not in (S.PENDING, S.CONFIRMED):
            raise OrderConflict(f"El pedido está {status_label(order.status)}.", "not_open")
        if version != order.version:
            raise OrderConflict("El pedido cambió después de ese resumen.", "outdated")
        if order.accepted_version == version:
            return False
        order.accepted_version = version
        order.accepted_at = timezone.now()
        order.save(update_fields=["accepted_version", "accepted_at"])
        OrderEvent.objects.create(
            order=order, kind=OrderEventKind.CUSTOMER_ACCEPTED, detail={"version": version}
        )
    return True


def correct_by_customer(
    order_id: int,
    version: int,
    *,
    lines: list[LineInput],
    delivery_date: date,
    window_from: time,
    window_to: time,
) -> Order:
    """El cliente corrigió su pedido Pendiente, visto en esa versión. Sin cambios, no
    queda nada en el historial."""
    with transaction.atomic():
        order = _lock(order_id)
        if order.status != S.PENDING:
            raise OrderConflict(f"El pedido está {status_label(order.status)}.", "not_open")
        if version != order.version:
            raise OrderConflict("El pedido cambió después de ese resumen.", "outdated")
        before = _customer_view(order)
        order = update_order(
            order_id,
            {"lines": lines, "delivery_date": delivery_date, "window_from": window_from, "window_to": window_to},
        )
        if order.version != version:
            OrderEvent.objects.create(
                order=order,
                kind=OrderEventKind.CUSTOMER_CORRECTED,
                detail={"version": order.version, "before": before, "after": _customer_view(order)},
            )
    return order


def _customer_view(order: Order) -> dict:
    """Lo que el cliente puede corregir, para el historial."""
    return {
        "lines": [
            {"product_id": line.product_id, "product": line.product.label, "quantity": line.quantity}
            for line in OrderLine.objects.filter(order=order).select_related("product")
        ],
        "delivery_date": order.delivery_date and order.delivery_date.isoformat(),
        "window_from": order.window_from and order.window_from.strftime("%H:%M"),
        "window_to": order.window_to and order.window_to.strftime("%H:%M"),
    }


def _copy_address_to_customer(order: Order) -> None:
    """La dirección del pedido pasa a ser la habitual del cliente. Los demás
    pedidos conservan la suya: copiaron la dirección al crearse."""
    customer = Customer.objects.select_for_update().get(pk=order.customer_id)
    customer.address = order.address
    customer.commune = order.commune
    for field, value in order.location_values().items():
        setattr(customer, field, value)
    customer.save(update_fields=["address", "commune", *order.location_values(), "updated_at"])


def _check_editable(order, changed, lines_changed, current, new_lines) -> None:
    status = order.status
    if status in (S.PENDING, S.CONFIRMED):
        return
    if status == S.OUT_FOR_DELIVERY:
        only_additions = new_lines is None or all(
            any(line["product"].pk == pid and line["quantity"] >= existing.quantity for line in new_lines)
            for pid, existing in current.items()
        )
        if changed or not only_additions:
            raise OrderConflict(
                "Durante el reparto solo puedes agregar bolsas: no se pueden quitar líneas, "
                "reducir cantidades ni cambiar otros datos.",
                "add_bags_only",
            )
        return
    if status == S.RESCHEDULED:
        if lines_changed or changed - set(DELIVERY_FIELDS):
            raise OrderConflict(
                "Un pedido reprogramado solo admite cambiar la fecha y la franja de entrega.",
                "delivery_only",
            )
        return
    if changed or lines_changed:
        raise OrderConflict(
            f"El pedido está {status_label(status)} y ya no se puede modificar.", "not_editable"
        )


def _replace_lines(order: Order, current: dict[int, OrderLine], new_lines: list[LineInput]) -> list[dict]:
    """Deja las líneas del pedido como `new_lines` y devuelve las bolsas agregadas.

    Las líneas existentes conservan su precio; las nuevas toman el vigente.
    """
    added: list[dict] = []
    wanted = {line["product"].pk: line for line in new_lines}
    for pid, line in current.items():
        if pid not in wanted:
            line.delete()
    for pid, line_input in wanted.items():
        quantity = line_input["quantity"]
        existing = current.get(pid)
        previous = existing.quantity if existing else 0
        if existing is None:
            product = line_input["product"]
            OrderLine.objects.create(
                order=order, product=product, quantity=quantity, unit_price=product.unit_price
            )
        elif quantity != existing.quantity:
            existing.quantity = quantity
            existing.save(update_fields=["quantity"])
        if quantity > previous:
            added.append(
                {
                    "product_id": pid,
                    "product": line_input["product"].label,
                    "added": quantity - previous,
                    "quantity": quantity,
                }
            )
    return added
