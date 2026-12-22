from rest_framework import serializers

from customers.normalization import InvalidMobileError, normalize_cl_mobile
from customers.serializers import INVALID_PHONE

from .models import DeliveryStatus, OutgoingMessage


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

    class Meta:
        model = OutgoingMessage
        fields = ["id", "to_status", "template", "status", "error_reason", "simulated", "created_at", "sent_at"]

    def get_status(self, message: OutgoingMessage) -> str:
        return DeliveryStatus.PENDING if message.status == DeliveryStatus.SENDING else message.status
