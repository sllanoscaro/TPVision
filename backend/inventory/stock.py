"""Stock por producto, calculado en cada consulta (nunca se guarda).

    entradas     = cargamentos no anulados + ajustes no anulados
    salidas      = bolsas de los pedidos En reparto, Entregado y Finalizado
    comprometido = bolsas de los pedidos Confirmado y Reprogramado

    en bodega  = entradas − salidas
    disponible = en bodega − comprometido

Pendiente y Cancelado no afectan el stock. Lee `orders.models`, pero no
importa `orders.services`, que sí usa este módulo para verificar el stock.
"""

from collections.abc import Iterable
from typing import NamedTuple

from django.db.models import Q, Sum

from orders.models import OrderLine, OrderStatus
from products.models import Product

from .models import ShipmentLine, StockAdjustment

# Las bolsas de estos pedidos ya salieron de la bodega.
OUT_STATUSES = frozenset({OrderStatus.OUT_FOR_DELIVERY, OrderStatus.DELIVERED, OrderStatus.FINALIZED})
# Las bolsas de estos pedidos están en bodega, pero prometidas.
COMMITTED_STATUSES = frozenset({OrderStatus.CONFIRMED, OrderStatus.RESCHEDULED})
# Estos no afectan el stock.
IGNORED_STATUSES = frozenset({OrderStatus.PENDING, OrderStatus.CANCELLED})


class Levels(NamedTuple):
    in_warehouse: int
    committed: int
    available: int


def _by_product(queryset, product_ids, field: str, **sums) -> dict[int, dict[str, int]]:
    if product_ids is not None:
        queryset = queryset.filter(**{f"{field}__in": product_ids})
    rows = queryset.values(field).annotate(**sums).order_by()
    return {row[field]: {key: row[key] or 0 for key in sums} for row in rows}


def levels(product_ids: Iterable[int] | None = None) -> dict[int, Levels]:
    """Cantidades de cada producto (todos, o solo `product_ids`), con ceros para
    los productos sin movimientos ni pedidos."""
    return _compute(product_ids)[0]


def report() -> list[dict[str, int]]:
    """Stock de todos los productos para Inventario, con las bolsas que salieron
    de bodega (`dispatched`) para enlazar a esos pedidos."""
    result, dispatched = _compute(None)
    return [
        {"product_id": pid, **result[pid]._asdict(), "dispatched": dispatched[pid]} for pid in sorted(result)
    ]


def _compute(product_ids: Iterable[int] | None) -> tuple[dict[int, Levels], dict[int, int]]:
    ids = None if product_ids is None else list(product_ids)
    shipped = _by_product(
        ShipmentLine.objects.filter(shipment__voided_at__isnull=True),
        ids,
        "product_id",
        total=Sum("quantity"),
    )
    adjusted = _by_product(
        StockAdjustment.objects.filter(voided_at__isnull=True), ids, "product_id", total=Sum("difference")
    )
    ordered = _by_product(
        OrderLine.objects.filter(order__status__in=OUT_STATUSES | COMMITTED_STATUSES),
        ids,
        "product_id",
        out=Sum("quantity", filter=Q(order__status__in=OUT_STATUSES)),
        committed=Sum("quantity", filter=Q(order__status__in=COMMITTED_STATUSES)),
    )
    all_ids = ids if ids is not None else Product.objects.values_list("pk", flat=True)
    result: dict[int, Levels] = {}
    dispatched: dict[int, int] = {}
    for pid in all_ids:
        entries = shipped.get(pid, {}).get("total", 0) + adjusted.get(pid, {}).get("total", 0)
        out = ordered.get(pid, {}).get("out", 0)
        committed = ordered.get(pid, {}).get("committed", 0)
        in_warehouse = entries - out
        result[pid] = Levels(in_warehouse, committed, in_warehouse - committed)
        dispatched[pid] = out
    return result, dispatched
