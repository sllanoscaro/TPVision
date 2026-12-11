from decimal import Decimal

from rest_framework import serializers

from customers.models import Commune
from geo.location import InvalidLocationToken, read_token

from .models import DispatchSettings, Vehicle

CAPACITY_INVALID = "La capacidad debe ser un número entero de kilogramos mayor que cero."
KM_PER_LITER_INVALID = "El rendimiento debe ser un número de kilómetros por litro mayor que cero."
ORIGIN_REQUIRED = "Previsualiza y confirma la ubicación del origen antes de guardarlo."
DIESEL_INVALID = "El precio del diésel debe ser un número entero de pesos mayor que cero."


class VehicleSerializer(serializers.ModelSerializer):
    name = serializers.CharField(
        max_length=80,
        error_messages={"blank": "Escribe el nombre del vehículo.", "required": "Escribe el nombre del vehículo."},
    )
    capacity_kg = serializers.IntegerField(
        min_value=1,
        max_value=100_000,
        error_messages={
            "required": CAPACITY_INVALID,
            "null": CAPACITY_INVALID,
            "invalid": CAPACITY_INVALID,
            "min_value": CAPACITY_INVALID,
            "max_value": "La capacidad es demasiado grande.",
        },
    )
    km_per_liter = serializers.DecimalField(
        max_digits=5,
        decimal_places=2,
        error_messages={
            "required": KM_PER_LITER_INVALID,
            "null": KM_PER_LITER_INVALID,
            "invalid": KM_PER_LITER_INVALID,
            "max_digits": "El rendimiento es demasiado grande.",
            "max_whole_digits": "El rendimiento es demasiado grande.",
            "max_decimal_places": "Usa como máximo dos decimales en el rendimiento.",
        },
    )

    class Meta:
        model = Vehicle
        fields = ["id", "name", "capacity_kg", "km_per_liter", "is_active", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_km_per_liter(self, value: Decimal) -> Decimal:
        if value <= 0:
            raise serializers.ValidationError(KM_PER_LITER_INVALID)
        return value


class DispatchSettingsSerializer(serializers.Serializer):
    """Origen (ubicado con `location_token`) y precio del diésel. Los campos que no
    se envían no cambian."""

    origin_address = serializers.CharField(max_length=200, required=False)
    origin_commune = serializers.ChoiceField(
        choices=Commune.choices,
        required=False,
        error_messages={"invalid_choice": "Elige Temuco o Padre Las Casas."},
    )
    location_token = serializers.CharField(required=False, allow_blank=True, write_only=True)
    diesel_price = serializers.IntegerField(
        required=False,
        min_value=1,
        max_value=1_000_000,
        error_messages={
            "null": DIESEL_INVALID,
            "invalid": DIESEL_INVALID,
            "min_value": DIESEL_INVALID,
            "max_value": "El precio del diésel es demasiado grande.",
        },
    )
    origin_formatted = serializers.CharField(read_only=True)
    origin_latitude = serializers.DecimalField(source="origin_lat", max_digits=9, decimal_places=6, read_only=True)
    origin_longitude = serializers.DecimalField(source="origin_lng", max_digits=9, decimal_places=6, read_only=True)
    origin_located = serializers.SerializerMethodField()
    updated_at = serializers.DateTimeField(read_only=True)

    def get_origin_located(self, settings: DispatchSettings) -> bool:
        return settings.origin is not None

    def validate(self, attrs):
        settings: DispatchSettings = self.instance
        address = attrs.get("origin_address", settings.origin_address).strip()
        commune = attrs.get("origin_commune", settings.origin_commune)
        token = attrs.pop("location_token", "")
        changed = (address, commune) != (settings.origin_address, settings.origin_commune)
        if not token and not changed:
            return attrs
        if not token:
            raise serializers.ValidationError({"location_token": [ORIGIN_REQUIRED]})
        try:
            confirmed = read_token(token, address=address, commune=commune)
        except InvalidLocationToken as exc:
            raise serializers.ValidationError({"location_token": [exc.message]}) from None
        attrs.update(
            origin_address=address,
            origin_commune=commune,
            origin_lat=confirmed.latitude,
            origin_lng=confirmed.longitude,
            origin_formatted=confirmed.formatted_address,
        )
        return attrs

    def update(self, settings: DispatchSettings, validated_data):
        for field, value in validated_data.items():
            setattr(settings, field, value)
        settings.save()
        return settings
