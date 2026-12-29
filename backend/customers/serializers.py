from rest_framework import serializers

from geo.location import location_fields

from .consent import set_shipment_notices
from .models import ConsentSource, Customer, ShipmentNotices
from .normalization import InvalidMobileError, normalize_cl_mobile

INVALID_PHONE = "El celular no es válido. Escribe un celular chileno, por ejemplo 9 1234 5678."
INCOMPLETE_WINDOW = "Ingresa la hora de inicio y la de término, o deja ambas vacías."
INVALID_WINDOW = "La franja no es válida: la hora de inicio debe ser anterior a la de término."
DUPLICATE_PHONE_CODE = "duplicate_phone"


def duplicate_phone_message(existing: Customer) -> str:
    message = f"Este celular ya está registrado a nombre de {existing.name}."
    if not existing.is_active:
        message += " Ese cliente está desactivado: puedes reactivarlo."
    return message


def duplicate_phone_details(existing: Customer) -> dict:
    """Cliente dueño del celular, para que el frontend lo enlace o lo reactive."""
    return {"id": existing.pk, "name": existing.name, "is_active": existing.is_active}


def validate_window(errors: dict, prefix: str, start, end) -> None:
    if (start is None) != (end is None):
        errors[f"{prefix}_from" if start is None else f"{prefix}_to"] = [INCOMPLETE_WINDOW]
    elif start is not None and start >= end:
        errors[f"{prefix}_to"] = [INVALID_WINDOW]


class CustomerSerializer(serializers.ModelSerializer):
    # Campo explícito: el celular se valida y se normaliza antes de comprobar
    # si ya existe (DRF compararía el texto tal como se escribió).
    phone = serializers.CharField(max_length=30)
    # Ubicación de la dirección habitual: el token de una previsualización
    # confirmada (POST /api/geo/preview/) o guardarla con ubicación pendiente.
    location_token = serializers.CharField(required=False, allow_blank=True, write_only=True)
    location_pending = serializers.BooleanField(required=False, default=False, write_only=True)
    shipment_notices = serializers.SerializerMethodField()
    # Solo se envía si el administrador cambió la casilla: así, una ficha abierta
    # hace rato no vuelve a suscribir a quien se dio de baja desde WhatsApp.
    accepts_shipment_notices = serializers.BooleanField(required=False, write_only=True)

    class Meta:
        model = Customer
        fields = [
            "id",
            "name",
            "phone",
            "address",
            "commune",
            "weekday_from",
            "weekday_to",
            "weekend_from",
            "weekend_to",
            "is_active",
            "needs_review",
            "latitude",
            "longitude",
            "formatted_address",
            "location_status",
            "location_token",
            "location_pending",
            "shipment_notices",
            "accepts_shipment_notices",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "latitude",
            "longitude",
            "formatted_address",
            "location_status",
            "created_at",
            "updated_at",
        ]

    def get_shipment_notices(self, customer: Customer) -> dict:
        return {
            "status": customer.shipment_notices,
            "changed_at": customer.shipment_notices_at,
            "source": customer.shipment_notices_source,
        }

    def create(self, validated_data):
        accepts = validated_data.pop("accepts_shipment_notices", None)
        customer = super().create(validated_data)
        self._set_notices(customer, accepts)
        return customer

    def update(self, instance, validated_data):
        accepts = validated_data.pop("accepts_shipment_notices", None)
        for field, value in validated_data.items():
            setattr(instance, field, value)
        # Solo lo que cambia: no pisa una baja que llegue por WhatsApp a la vez.
        instance.save(update_fields=[*validated_data, "updated_at"])
        self._set_notices(instance, accepts)
        return instance

    @staticmethod
    def _set_notices(customer: Customer, accepts: bool | None) -> None:
        if accepts:
            set_shipment_notices(customer, ShipmentNotices.GRANTED, ConsentSource.ADMIN)
        elif accepts is False and customer.shipment_notices != ShipmentNotices.UNSET:
            # Sin respuesta ya significa que no recibe avisos: no es una baja.
            set_shipment_notices(customer, ShipmentNotices.WITHDRAWN, ConsentSource.ADMIN)

    def validate_phone(self, value: str) -> str:
        try:
            phone = normalize_cl_mobile(value)
        except InvalidMobileError:
            raise serializers.ValidationError(INVALID_PHONE, code="invalid_phone") from None
        others = Customer.objects.filter(phone=phone)
        if self.instance is not None:
            others = others.exclude(pk=self.instance.pk)
        existing = others.first()
        if existing is not None:
            # La vista agrega los datos del cliente existente a la respuesta.
            self.context["duplicate_of"] = existing
            raise serializers.ValidationError(
                duplicate_phone_message(existing), code=DUPLICATE_PHONE_CODE
            )
        return phone

    def validate_needs_review(self, value: bool) -> bool:
        """La marca la pone solo el registro por WhatsApp; desde la API únicamente se quita."""
        if value and not (self.instance is not None and self.instance.needs_review):
            raise serializers.ValidationError("Un cliente solo queda por revisar al registrarse por WhatsApp.")
        return value

    def validate(self, attrs):
        errors: dict[str, list[str]] = {}
        for prefix in ("weekday", "weekend"):
            start_field, end_field = f"{prefix}_from", f"{prefix}_to"
            start = attrs.get(start_field, getattr(self.instance, start_field, None))
            end = attrs.get(end_field, getattr(self.instance, end_field, None))
            validate_window(errors, prefix, start, end)
        if errors:
            raise serializers.ValidationError(errors)
        attrs.update(self._location(attrs))
        return attrs

    def _location(self, attrs) -> dict:
        """Ubicación a guardar: se exige solo si cambia la dirección o la comuna.

        Un token válido se aplica aunque la dirección no cambie (por ejemplo,
        para ubicar a un cliente que había quedado con ubicación pendiente).
        """
        token = attrs.pop("location_token", "")
        pending = attrs.pop("location_pending", False)
        address = attrs.get("address", getattr(self.instance, "address", ""))
        commune = attrs.get("commune", getattr(self.instance, "commune", ""))
        changed = self.instance is None or (
            address.strip() != self.instance.address or commune != self.instance.commune
        )
        if not token and not changed:
            return {}
        return location_fields(token=token, pending=pending, address=address, commune=commune)
