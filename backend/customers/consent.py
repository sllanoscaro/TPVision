"""Consentimiento para los avisos de cargamento por WhatsApp (decisión 1 del
diseño del change avisos-de-cargamento-whatsapp)."""

from datetime import datetime

from django.db import transaction
from django.utils import timezone

from .models import Customer, ShipmentNoticeChange


def set_shipment_notices(customer: Customer, status: str, source: str, at: datetime | None = None) -> bool:
    """Cambia el consentimiento y lo agrega al historial. Devuelve si hubo un cambio.

    No hace nada si ya tenía ese estado o si `at` es anterior al último cambio:
    Meta puede entregar tarde el toque de un botón.
    """
    at = at or timezone.now()
    with transaction.atomic():
        current = Customer.objects.select_for_update().filter(pk=customer.pk).first()
        if current is None:
            return False
        last = current.shipment_notices_at
        # Meta informa la hora en segundos: se compara sin la fracción.
        changed = current.shipment_notices != status and (last is None or at >= last.replace(microsecond=0))
        if changed:
            current.shipment_notices = status
            current.shipment_notices_at = at
            current.shipment_notices_source = source
            current.save(
                update_fields=["shipment_notices", "shipment_notices_at", "shipment_notices_source", "updated_at"]
            )
            ShipmentNoticeChange.objects.create(customer=current, status=status, source=source, changed_at=at)
    for field in ("shipment_notices", "shipment_notices_at", "shipment_notices_source", "updated_at"):
        setattr(customer, field, getattr(current, field))
    return changed
