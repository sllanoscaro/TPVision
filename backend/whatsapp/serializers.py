from rest_framework import serializers

from customers.models import Commune
from customers.normalization import InvalidMobileError, normalize_cl_mobile
from customers.serializers import INVALID_PHONE

from inventory.models import Shipment
from products.models import Product

from .audience import Filters
from .models import BroadcastKind, DeliveryStatus, MessageKind, OutgoingMessage

INVALID_RANGE = "La fecha de inicio debe ser anterior o igual a la de término."


class ContactSerializer(serializers.Serializer):
    """Celular de contacto de la respuesta automática. Vacío la desactiva."""

    admin_phone = serializers.CharField(allow_blank=True, max_length=30, trim_whitespace=True)
    updated_at = serializers.DateTimeField(read_only=True)

    def validate_admin_phone(self, value: str) -> str:
        if not value:
            return ""
        try:
            return normalize_cl_mobile(value)
        except InvalidMobileError:
            raise serializers.ValidationError(INVALID_PHONE, code="invalid_phone") from None


class NotificationSerializer(serializers.ModelSerializer):
    # SENDING es interno: para el administrador sigue pendiente.
    status = serializers.SerializerMethodField()
    # Solo en un resumen: la versión del pedido que vio el cliente.
    version = serializers.SerializerMethodField()

    class Meta:
        model = OutgoingMessage
        fields = [
            "id",
            "kind",
            "to_status",
            "version",
            "template",
            "status",
            "error_reason",
            "simulated",
            "created_at",
            "sent_at",
        ]

    def get_version(self, message: OutgoingMessage) -> int | None:
        return message.params.get("version") if message.kind == MessageKind.ORDER_SUMMARY else None

    def get_status(self, message: OutgoingMessage) -> str:
        return DeliveryStatus.PENDING if message.status == DeliveryStatus.SENDING else message.status


class BroadcastTargetSerializer(serializers.Serializer):
    """Qué se envía: el aviso de un cargamento o la invitación."""

    kind = serializers.ChoiceField(choices=BroadcastKind.choices)
    shipment = serializers.PrimaryKeyRelatedField(queryset=Shipment.objects.all(), required=False, default=None)

    def validate(self, attrs):
        if attrs["kind"] == BroadcastKind.SHIPMENT and attrs["shipment"] is None:
            raise serializers.ValidationError({"shipment": ["Indica el cargamento."]})
        if attrs["kind"] == BroadcastKind.INVITATION:
            attrs["shipment"] = None
        return attrs


class BroadcastPreviewSerializer(BroadcastTargetSerializer):
    commune = serializers.ChoiceField(choices=Commune.choices, required=False, allow_blank=True, default="")
    product = serializers.PrimaryKeyRelatedField(queryset=Product.objects.all(), required=False, default=None)
    last_order_from = serializers.DateField(required=False, default=None)
    last_order_to = serializers.DateField(required=False, default=None)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        start, end = attrs.pop("last_order_from"), attrs.pop("last_order_to")
        if start and end and start > end:
            raise serializers.ValidationError({"last_order_to": [INVALID_RANGE]})
        product = attrs.pop("product")
        attrs["filters"] = Filters(
            commune=attrs.pop("commune"),
            product=product and product.pk,
            last_order_from=start,
            last_order_to=end,
        )
        return attrs


class BroadcastCreateSerializer(BroadcastPreviewSerializer):
    # Los clientes que mostró la vista previa.
    customers = serializers.ListField(child=serializers.IntegerField(min_value=1), allow_empty=False, max_length=2000)
