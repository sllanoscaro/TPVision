"""Envíos masivos: textos, creación, revisión previa al envío y resultado
(decisiones 5, 6 y 9 del diseño del change avisos-de-cargamento-whatsapp)."""

from dataclasses import dataclass

from django.db import transaction
from django.db.models import QuerySet

from customers.models import Customer
from inventory.models import Shipment

from . import audience
from .models import Broadcast, BroadcastKind, DeliveryStatus as D, MessageKind, OutgoingMessage


@dataclass(frozen=True)
class Template:
    """Copia local de una plantilla de Meta, para la vista previa. El texto que recibe
    el cliente es el aprobado en Meta: si cambia allá, hay que cambiarlo aquí."""

    name: str
    text: str
    button: str


TEMPLATES = {
    BroadcastKind.SHIPMENT: Template(
        name="cargamento_disponible",
        text=(
            "Hola {nombre}!, nos llegó un nuevo cargamento de pellets: {productos}. "
            "Si quieres hacer un pedido, responde este mensaje y te enviaremos nuestro contacto."
        ),
        button="No recibir más avisos",
    ),
    BroadcastKind.INVITATION: Template(
        name="invitacion_cargamentos",
        text=(
            "Hola {nombre}!, ahora podemos avisarte por WhatsApp cuando nos llegue un cargamento de pellets. "
            "Si quieres recibir estos avisos, toca el botón. Podrás dejar de recibirlos cuando quieras."
        ),
        button="Quiero recibir avisos",
    ),
}
SAMPLE_NAME = "María"


class BroadcastConflict(Exception):
    def __init__(self, message: str, code: str):
        super().__init__(message)
        self.message = message
        self.code = code


def joined(items: list[str]) -> str:
    """"A", "A y B", "A, B y C"."""
    return " y ".join(filter(None, [", ".join(items[:-1]), *items[-1:]]))


def params_for(kind: str, shipment: Shipment | None, name: str) -> dict[str, str]:
    params = {"nombre": name}
    if kind == BroadcastKind.SHIPMENT:
        params["productos"] = joined([line.product.label for line in shipment.lines.select_related("product")])
    return params


def preview_text(kind: str, shipment: Shipment | None, name: str = "") -> str:
    return TEMPLATES[kind].text.format(**params_for(kind, shipment, name or SAMPLE_NAME))


def ensure_not_voided(shipment: Shipment | None) -> None:
    if shipment is not None and shipment.voided_at is not None:
        raise BroadcastConflict("Este cargamento está anulado: no se puede avisar a los clientes.", "shipment_voided")


def create(kind: str, shipment: Shipment | None, filters: audience.Filters, customer_ids: list[int]) -> Broadcast:
    """Crea el envío para los clientes que el administrador vio en la vista previa.

    Bloquea sus filas y vuelve a revisar cada uno: quien se dio de baja entretanto
    queda fuera, y una segunda confirmación simultánea ya no encuentra a nadie.
    """
    with transaction.atomic():
        if shipment is not None:
            shipment = Shipment.objects.select_for_update().get(pk=shipment.pk)
        ensure_not_voided(shipment)
        chosen = Customer.objects.filter(pk__in=customer_ids)
        # Consulta aparte: tras esperar el bloqueo, `eligible` lee los datos ya confirmados.
        list(chosen.order_by("pk").select_for_update().values_list("pk", flat=True))
        recipients = list(audience.eligible(chosen, kind, shipment))
        if not recipients:
            raise BroadcastConflict(
                "Ninguno de esos clientes puede recibir el mensaje ahora. Revisa la lista actualizada.",
                "no_recipients",
            )
        broadcast = Broadcast.objects.create(kind=kind, shipment=shipment, filters=filters.as_json())
        base = params_for(kind, shipment, "")
        OutgoingMessage.objects.bulk_create(
            OutgoingMessage(
                kind=audience.MESSAGE_KIND[kind],
                broadcast=broadcast,
                customer=customer,
                template=TEMPLATES[kind].name,
                params={**base, "nombre": customer.name},
            )
            for customer in recipients
        )
    return broadcast


def blocked(message: OutgoingMessage) -> tuple[str, str] | None:
    """Por qué un mensaje en cola ya no debe salir: (código, motivo), o None.

    Entre la confirmación y el envío pueden pasar horas, por los reintentos.
    """
    customer = message.customer
    if customer is None:
        return "not_eligible", "El cliente fue eliminado antes del envío."
    if not customer.is_active:
        return "not_eligible", "El cliente fue desactivado antes del envío."
    if message.kind == MessageKind.SHIPMENT_NOTICE:
        if message.broadcast.shipment.voided_at is not None:
            return "shipment_voided", "El cargamento se anuló antes del envío."
        if customer.shipment_notices != audience.REQUIRED_CONSENT[BroadcastKind.SHIPMENT]:
            return "not_eligible", "El cliente dejó de aceptar avisos de cargamento antes del envío."
    elif customer.shipment_notices != audience.REQUIRED_CONSENT[BroadcastKind.INVITATION]:
        return "not_eligible", "El cliente ya había respondido si quiere recibir avisos."
    return None


def results(kind: str, shipment: Shipment | None) -> list[dict]:
    broadcasts: QuerySet[Broadcast] = Broadcast.objects.filter(kind=kind, shipment=shipment).prefetch_related(
        "messages__customer"
    )
    return [_result(broadcast) for broadcast in broadcasts]


def _result(broadcast: Broadcast) -> dict:
    messages = list(broadcast.messages.all())
    failed = [m for m in messages if m.status == D.FAILED]
    reached = sum(m.status in (D.DELIVERED, D.READ) for m in messages)
    return {
        "id": broadcast.pk,
        "created_at": broadcast.created_at,
        "total": len(messages),
        "reached": reached,
        "on_the_way": len(messages) - reached - len(failed),
        "failed": len(failed),
        "simulated": any(m.simulated for m in messages),
        "failures": [
            {
                "id": m.pk,
                "customer": m.customer_id,
                "name": m.customer.name if m.customer else "Cliente eliminado",
                "reason": m.error_reason,
            }
            for m in failed
        ],
    }
