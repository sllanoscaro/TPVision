"""Destinatarios de un envío masivo (decisión 4 del diseño del change
avisos-de-cargamento-whatsapp). La vista previa y el envío usan las mismas reglas.
"""

from dataclasses import dataclass
from datetime import date, timedelta

from django.db.models import Exists, Max, OuterRef, Q, QuerySet, Subquery
from django.utils import timezone

from customers.models import Customer, ShipmentNotices
from inventory.models import Shipment
from orders.models import Order, OrderLine, OrderStatus

from .models import BroadcastKind, DeliveryStatus, MessageKind, OutgoingMessage

# Meta limitó los mensajes de marketing que recibe la persona: pide esperar un día.
LIMITED_CODE = "131049"
LIMITED_WAIT = timedelta(hours=24)
# El envío se interrumpió y pudo haber llegado: no se repite.
INTERRUPTED_CODE = "interrupted"

MESSAGE_KIND = {
    BroadcastKind.SHIPMENT: MessageKind.SHIPMENT_NOTICE,
    BroadcastKind.INVITATION: MessageKind.INVITATION,
}
# Consentimiento que debe tener el cliente para recibir cada envío.
REQUIRED_CONSENT = {
    BroadcastKind.SHIPMENT: ShipmentNotices.GRANTED,
    BroadcastKind.INVITATION: ShipmentNotices.UNSET,
}


@dataclass(frozen=True)
class Filters:
    commune: str = ""
    product: int | None = None
    # Fecha de registro del último pedido, en hora de Chile.
    last_order_from: date | None = None
    last_order_to: date | None = None

    def as_json(self) -> dict:
        values = {
            "commune": self.commune,
            "product": self.product,
            "last_order_from": self.last_order_from and self.last_order_from.isoformat(),
            "last_order_to": self.last_order_to and self.last_order_to.isoformat(),
        }
        return {name: value for name, value in values.items() if value}


def filtered(filters: Filters) -> QuerySet[Customer]:
    """Clientes activos que cumplen los filtros. Los pedidos cancelados no cuentan."""
    customers = Customer.objects.filter(is_active=True)
    if filters.commune:
        customers = customers.filter(commune=filters.commune)
    if filters.product:
        customers = customers.filter(
            Exists(
                OrderLine.objects.filter(order__customer=OuterRef("pk"), product=filters.product).exclude(
                    order__status=OrderStatus.CANCELLED
                )
            )
        )
    if filters.last_order_from or filters.last_order_to:
        last_order = (
            Order.objects.filter(customer=OuterRef("pk"))
            .exclude(status=OrderStatus.CANCELLED)
            .order_by()
            .values("customer")
            .annotate(last=Max("created_at"))
            .values("last")
        )
        customers = customers.annotate(last_order_at=Subquery(last_order))
        if filters.last_order_from:
            customers = customers.filter(last_order_at__date__gte=filters.last_order_from)
        if filters.last_order_to:
            customers = customers.filter(last_order_at__date__lte=filters.last_order_to)
    return customers


def with_previous(customers: QuerySet[Customer], kind: str, shipment: Shipment | None) -> QuerySet[Customer]:
    """Anota `already_sent` (ya lo recibió, va en camino o pudo haberle llegado) y
    `limited` (Meta lo limitó hace menos de 24 horas). Los demás fallos se pueden repetir."""
    previous = OutgoingMessage.objects.filter(customer=OuterRef("pk"), kind=MESSAGE_KIND[kind])
    if shipment is not None:
        previous = previous.filter(broadcast__shipment=shipment)
    limited = Q(
        status=DeliveryStatus.FAILED, error_code=LIMITED_CODE, updated_at__gt=timezone.now() - LIMITED_WAIT
    )
    return customers.annotate(
        already_sent=Exists(previous.filter(~Q(status=DeliveryStatus.FAILED) | Q(error_code=INTERRUPTED_CODE))),
        limited=Exists(previous.filter(limited)),
    )


def eligible(customers: QuerySet[Customer], kind: str, shipment: Shipment | None) -> QuerySet[Customer]:
    return with_previous(customers, kind, shipment).filter(
        is_active=True, shipment_notices=REQUIRED_CONSENT[kind], already_sent=False, limited=False
    )


def excluded(customers: QuerySet[Customer], kind: str, shipment: Shipment | None) -> dict[str, int]:
    """Cuántos clientes que cumplen los filtros quedan fuera, por motivo: un estado de
    consentimiento (`UNSET`, `GRANTED`, `WITHDRAWN`), `ALREADY_SENT` o `LIMITED`."""
    counts: dict[str, int] = {}
    rows = with_previous(customers, kind, shipment).values_list("shipment_notices", "already_sent", "limited")
    for consent, already_sent, limited in rows:
        if consent != REQUIRED_CONSENT[kind]:
            reason = consent
        elif already_sent:
            reason = "ALREADY_SENT"
        elif limited:
            reason = "LIMITED"
        else:
            continue
        counts[reason] = counts.get(reason, 0) + 1
    return counts
