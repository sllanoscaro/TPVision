"""Operaciones de inventario: cargamentos, ajustes por conteo y sus anulaciones.

- `InventoryValidationError` (400): datos inválidos, con errores por campo.
- `InventoryConflict` (409): la operación no se puede hacer en el estado actual.

Las operaciones que dependen del stock bloquean las filas de los productos
(`select_for_update`, ordenadas por `pk`), igual que la verificación de stock
de los pedidos, para que dos operaciones simultáneas no se pisen.
"""

from datetime import date
from typing import TypedDict

from django.db import transaction
from django.utils import timezone

from products.models import Product

from . import stock
from .models import Shipment, ShipmentLine, StockAdjustment

NO_LINES = "Agrega al menos un producto."
INVALID_QUANTITY = "La cantidad debe ser un número entero de bolsas mayor que cero."
INVALID_COUNT = "Ingresa la cantidad de bolsas contadas, como un número entero mayor o igual que cero."
FUTURE_DATE = "La fecha de llegada no puede ser posterior a hoy."
NO_DATE = "Ingresa la fecha de llegada."


class ShipmentLineInput(TypedDict):
    product: Product
    quantity: int


class InventoryValidationError(Exception):
    def __init__(self, errors: dict):
        super().__init__(errors)
        self.errors = errors


class InventoryConflict(Exception):
    def __init__(self, message: str, code: str, extra: dict | None = None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.extra = extra or {}


def _is_count(value, minimum: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= minimum


def bags(n: int) -> str:
    return f"{n} bolsa" if abs(n) == 1 else f"{n} bolsas"


def lock_products(product_ids) -> list[Product]:
    """Bloquea los productos en orden de `pk`, para evitar bloqueos cruzados."""
    return list(Product.objects.select_for_update().filter(pk__in=list(product_ids)).order_by("pk"))


# --- Cargamentos -------------------------------------------------------------


def register_shipment(*, arrival_date: date | None, lines: list[ShipmentLineInput]) -> Shipment:
    errors: dict = {}
    if arrival_date is None:
        errors["arrival_date"] = [NO_DATE]
    elif arrival_date > timezone.localdate():
        errors["arrival_date"] = [FUTURE_DATE]
    if not lines:
        errors["lines"] = [NO_LINES]
    else:
        line_errors: dict[str, dict[str, list[str]]] = {}
        seen: set[int] = set()
        for index, line in enumerate(lines):
            product, quantity = line.get("product"), line.get("quantity")
            line_error: dict[str, list[str]] = {}
            if product is None:
                line_error["product"] = ["Elige un producto."]
            elif product.pk in seen:
                line_error["product"] = [f"{product.label} ya está en el cargamento: suma las bolsas en una línea."]
            elif not product.is_active:
                line_error["product"] = [f"{product.label} está desactivado: elige otro producto."]
            if product is not None:
                seen.add(product.pk)
            if not _is_count(quantity, 1):
                line_error["quantity"] = [INVALID_QUANTITY]
            if line_error:
                line_errors[str(index)] = line_error
        if line_errors:
            errors["lines"] = line_errors
    if errors:
        raise InventoryValidationError(errors)

    with transaction.atomic():
        shipment = Shipment.objects.create(arrival_date=arrival_date)
        ShipmentLine.objects.bulk_create(
            ShipmentLine(shipment=shipment, product=line["product"], quantity=line["quantity"])
            for line in lines
        )
    return shipment


def void_shipment(shipment_id: int) -> Shipment:
    with transaction.atomic():
        shipment = Shipment.objects.select_for_update().get(pk=shipment_id)
        if shipment.voided_at is not None:
            raise InventoryConflict("Este cargamento ya está anulado.", "already_voided")
        shipment.voided_at = timezone.now()
        shipment.save(update_fields=["voided_at"])
    return shipment


# --- Ajustes por conteo --------------------------------------------------------


def register_count(*, product: Product, counted: int, expected: int, note: str = "") -> StockAdjustment:
    """Registra la diferencia entre lo contado y lo que hay en bodega según el sistema.

    `expected` es el valor en bodega que vio el administrador: si cambió
    entretanto (por ejemplo, salió un pedido a reparto), responde 409
    `stock_changed` con el valor actual, para no guardar una diferencia que no
    vio. Admite productos desactivados.
    """
    errors: dict = {}
    if not _is_count(counted, 0):
        errors["counted"] = [INVALID_COUNT]
    if not isinstance(expected, int) or isinstance(expected, bool):
        errors["expected"] = ["Falta el valor esperado en bodega."]
    note = (note or "").strip()
    if len(note) > 200:
        errors["note"] = ["La nota puede tener hasta 200 caracteres."]
    if errors:
        raise InventoryValidationError(errors)

    with transaction.atomic():
        lock_products([product.pk])
        in_warehouse = stock.levels([product.pk])[product.pk].in_warehouse
        if in_warehouse != expected:
            raise InventoryConflict(
                f"El stock cambió mientras contabas: ahora hay {bags(in_warehouse)} en bodega. "
                "Revisa la diferencia.",
                "stock_changed",
                {"in_warehouse": in_warehouse},
            )
        if counted == in_warehouse:
            raise InventoryConflict(
                "El conteo coincide con el stock: no hay nada que ajustar.", "count_matches"
            )
        return StockAdjustment.objects.create(
            product=product,
            counted=counted,
            expected=in_warehouse,
            difference=counted - in_warehouse,
            note=note,
        )


def void_adjustment(adjustment_id: int) -> StockAdjustment:
    with transaction.atomic():
        adjustment = StockAdjustment.objects.select_for_update().get(pk=adjustment_id)
        if adjustment.voided_at is not None:
            raise InventoryConflict("Este ajuste ya está anulado.", "already_voided")
        adjustment.voided_at = timezone.now()
        adjustment.save(update_fields=["voided_at"])
    return adjustment
