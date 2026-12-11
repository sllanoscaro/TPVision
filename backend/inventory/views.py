from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from . import services, stock
from .models import Shipment, StockAdjustment
from .serializers import (
    AdjustmentWriteSerializer,
    ShipmentWriteSerializer,
    adjustment_data,
    shipment_data,
)

DEFAULT_LIMIT = 50
MAX_LIMIT = 200


class InventoryView(APIView):
    """Traduce los errores de `inventory.services` a 400 y 409 `{detail, code, ...}`."""

    def handle_exception(self, exc):
        if isinstance(exc, services.InventoryValidationError):
            exc = ValidationError(exc.errors)
        elif isinstance(exc, services.InventoryConflict):
            return Response(
                {"detail": exc.message, "code": exc.code, **exc.extra}, status=status.HTTP_409_CONFLICT
            )
        return super().handle_exception(exc)


def _shipment(pk: int) -> Shipment:
    return Shipment.objects.prefetch_related("lines__product").get(pk=pk)


def _adjustment(pk: int) -> StockAdjustment:
    return StockAdjustment.objects.select_related("product").get(pk=pk)


class StockView(InventoryView):
    """`GET /api/inventory/stock/`: en bodega, comprometido y disponible de cada producto."""

    def get(self, request):
        return Response(
            [
                {"product_id": pid, **levels._asdict()}
                for pid, levels in sorted(stock.levels().items())
            ]
        )


class ShipmentCreateView(InventoryView):
    """`POST /api/inventory/shipments/`: `{arrival_date, lines: [{product, quantity}]}`."""

    def post(self, request):
        serializer = ShipmentWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        shipment = services.register_shipment(**serializer.validated_data)
        return Response(shipment_data(_shipment(shipment.pk)), status=status.HTTP_201_CREATED)


class ShipmentVoidView(InventoryView):
    """`POST /api/inventory/shipments/{id}/void/`: anula el cargamento (definitivo)."""

    def post(self, request, pk: int):
        get_object_or_404(Shipment, pk=pk)
        services.void_shipment(pk)
        return Response(shipment_data(_shipment(pk)))


class AdjustmentCreateView(InventoryView):
    """`POST /api/inventory/adjustments/`: `{product, counted, expected, note}`."""

    def post(self, request):
        serializer = AdjustmentWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        adjustment = services.register_count(**serializer.validated_data)
        return Response(adjustment_data(_adjustment(adjustment.pk)), status=status.HTTP_201_CREATED)


class AdjustmentVoidView(InventoryView):
    """`POST /api/inventory/adjustments/{id}/void/`: anula el ajuste (definitivo)."""

    def post(self, request, pk: int):
        get_object_or_404(StockAdjustment, pk=pk)
        services.void_adjustment(pk)
        return Response(adjustment_data(_adjustment(pk)))


def _page_param(params, name: str, default: int, maximum: int | None = None) -> int:
    value = params.get(name, "").strip()
    if not value:
        return default
    if not value.isdigit():
        raise ValidationError({name: ["Usa un número entero mayor o igual que cero."]})
    number = int(value)
    return min(number, maximum) if maximum is not None else number


class MovementsView(InventoryView):
    """`GET /api/inventory/movements/?limit=50&offset=0`.

    Cargamentos y ajustes mezclados, del más reciente al más antiguo: por fecha
    (la de llegada o la local del ajuste) y luego por `created_at`. Se leen
    `offset + limit + 1` de cada tabla y se mezclan aquí: para el volumen del
    negocio no hace falta un cursor.
    """

    def get(self, request):
        limit = max(1, _page_param(request.query_params, "limit", DEFAULT_LIMIT, MAX_LIMIT))
        offset = _page_param(request.query_params, "offset", 0)
        window = offset + limit + 1
        shipments = Shipment.objects.prefetch_related("lines__product").order_by(
            "-arrival_date", "-created_at", "-id"
        )[:window]
        adjustments = StockAdjustment.objects.select_related("product").order_by("-created_at", "-id")[:window]
        keyed = [((s.arrival_date, s.created_at, s.pk), shipment_data, s) for s in shipments] + [
            ((timezone.localdate(a.created_at), a.created_at, a.pk), adjustment_data, a) for a in adjustments
        ]
        keyed.sort(key=lambda item: item[0], reverse=True)
        page = [present(obj) for _, present, obj in keyed[offset : offset + limit]]
        return Response({"results": page, "has_more": len(keyed) > offset + limit})
