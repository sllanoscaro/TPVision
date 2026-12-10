from rest_framework import serializers

from .models import Customer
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
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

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

    def validate(self, attrs):
        errors: dict[str, list[str]] = {}
        for prefix in ("weekday", "weekend"):
            start_field, end_field = f"{prefix}_from", f"{prefix}_to"
            start = attrs.get(start_field, getattr(self.instance, start_field, None))
            end = attrs.get(end_field, getattr(self.instance, end_field, None))
            validate_window(errors, prefix, start, end)
        if errors:
            raise serializers.ValidationError(errors)
        return attrs
