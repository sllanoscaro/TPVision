from django.utils import timezone
from rest_framework import serializers

from products.models import Product

from . import services
from .models import Shipment, StockAdjustment

PRODUCT_ERRORS = {
    "required": "Elige un producto.",
    "null": "Elige un producto.",
    "does_not_exist": "El producto elegido no existe.",
    "incorrect_type": "Elige un producto.",
}


# --- Escritura ---------------------------------------------------------------


class ShipmentLineInputSerializer(serializers.Serializer):
    product = serializers.PrimaryKeyRelatedField(queryset=Product.objects.all(), error_messages=PRODUCT_ERRORS)
    quantity = serializers.IntegerField(
        min_value=1,
        max_value=1_000_000,
        error_messages={
            "required": services.INVALID_QUANTITY,
            "null": services.INVALID_QUANTITY,
            "invalid": services.INVALID_QUANTITY,
            "min_value": services.INVALID_QUANTITY,
            "max_value": "La cantidad es demasiado grande.",
        },
    )


class ShipmentWriteSerializer(serializers.Serializer):
    arrival_date = serializers.DateField(
        error_messages={
            "required": services.NO_DATE,
            "null": services.NO_DATE,
            "invalid": "Usa una fecha con el formato AAAA-MM-DD.",
        }
    )
    # Vacía se acepta aquí para que el servicio dé su mensaje.
    lines = ShipmentLineInputSerializer(
        many=True, error_messages={"required": services.NO_LINES, "null": services.NO_LINES, "not_a_list": services.NO_LINES}
    )


class AdjustmentWriteSerializer(serializers.Serializer):
    product = serializers.PrimaryKeyRelatedField(queryset=Product.objects.all(), error_messages=PRODUCT_ERRORS)
    counted = serializers.IntegerField(
        min_value=0,
        max_value=1_000_000,
        error_messages={
            "required": services.INVALID_COUNT,
            "null": services.INVALID_COUNT,
            "invalid": services.INVALID_COUNT,
            "min_value": services.INVALID_COUNT,
            "max_value": "La cantidad es demasiado grande.",
        },
    )
    expected = serializers.IntegerField(
        error_messages={"required": "Falta el valor esperado en bodega.", "invalid": "Falta el valor esperado en bodega."}
    )
    note = serializers.CharField(
        max_length=200,
        required=False,
        allow_blank=True,
        default="",
        error_messages={"max_length": "La nota puede tener hasta 200 caracteres."},
    )


# --- Lectura -----------------------------------------------------------------


def shipment_data(shipment: Shipment) -> dict:
    lines = [
        {"product_id": line.product_id, "product": line.product.label, "quantity": line.quantity}
        for line in shipment.lines.all()
    ]
    return {
        "type": "shipment",
        "id": shipment.pk,
        "date": shipment.arrival_date.isoformat(),
        "created_at": serializers.DateTimeField().to_representation(shipment.created_at),
        "voided_at": _datetime(shipment.voided_at),
        "lines": lines,
        "bags": sum(line["quantity"] for line in lines),
        # Si ya se avisó a clientes de este cargamento por WhatsApp.
        "has_notices": bool(shipment.broadcasts.all()),
    }


def adjustment_data(adjustment: StockAdjustment) -> dict:
    return {
        "type": "adjustment",
        "id": adjustment.pk,
        "date": timezone.localdate(adjustment.created_at).isoformat(),
        "created_at": serializers.DateTimeField().to_representation(adjustment.created_at),
        "voided_at": _datetime(adjustment.voided_at),
        "product_id": adjustment.product_id,
        "product": adjustment.product.label,
        "counted": adjustment.counted,
        "expected": adjustment.expected,
        "difference": adjustment.difference,
        "note": adjustment.note,
    }


def _datetime(value):
    return None if value is None else serializers.DateTimeField().to_representation(value)
