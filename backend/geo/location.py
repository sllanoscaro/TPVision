"""Token de ubicación: liga una previsualización confirmada a la dirección guardada.

`POST /api/geo/preview/` entrega un `location_token` firmado con la dirección,
la comuna y lo que encontró Google. Al guardar un cliente, un pedido o el
origen, el backend lo verifica: firma válida, menos de 30 minutos y la misma
dirección y comuna del formulario. Así no se llama a Google por segunda vez y
las coordenadas siempre corresponden a la dirección guardada.
"""

from dataclasses import dataclass
from decimal import Decimal

from django.core import signing
from rest_framework import serializers

from .google import GeocodeResult
from .models import LocationStatus
from .points import Point

SALT = "geo.location"
MAX_AGE_SECONDS = 30 * 60

EXPIRED = "La ubicación confirmada venció. Vuelve a previsualizar la dirección."
INVALID = "La ubicación confirmada no es válida. Vuelve a previsualizar la dirección."
CHANGED = "Cambiaste la dirección después de previsualizarla. Vuelve a previsualizarla y confirma la ubicación."
REQUIRED = "Previsualiza y confirma la ubicación de la dirección, o guárdala con ubicación pendiente."


def maps_url(point: Point) -> str:
    """Enlace de Maps URLs que abre la ubicación (en la app del teléfono si está instalada)."""
    return f"https://www.google.com/maps/search/?api=1&query={point.lat:f}%2C{point.lng:f}"


def make_token(address: str, commune: str, result: GeocodeResult) -> str:
    return signing.dumps(
        {
            "address": address,
            "commune": commune,
            "lat": f"{result.latitude:f}",
            "lng": f"{result.longitude:f}",
            "formatted_address": result.formatted_address,
        },
        salt=SALT,
    )


@dataclass(frozen=True)
class ConfirmedLocation:
    latitude: Decimal
    longitude: Decimal
    formatted_address: str

    def fields(self) -> dict:
        """Valores de los campos de `geo.models.Located`."""
        return {
            "latitude": self.latitude,
            "longitude": self.longitude,
            "formatted_address": self.formatted_address,
            "location_status": LocationStatus.LOCATED,
        }


class InvalidLocationToken(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


def read_token(token: str, *, address: str, commune: str) -> ConfirmedLocation:
    try:
        data = signing.loads(token, salt=SALT, max_age=MAX_AGE_SECONDS)
    except signing.SignatureExpired:
        raise InvalidLocationToken(EXPIRED) from None
    except signing.BadSignature:
        raise InvalidLocationToken(INVALID) from None
    if data.get("address") != address.strip() or data.get("commune") != commune:
        raise InvalidLocationToken(CHANGED)
    point = Point.of(data["lat"], data["lng"])
    return ConfirmedLocation(point.lat, point.lng, data.get("formatted_address", ""))


# --- Uso desde los serializadores --------------------------------------------

PENDING_FIELDS = {
    "latitude": None,
    "longitude": None,
    "formatted_address": None,
    "location_status": LocationStatus.PENDING,
}


def location_fields(*, token: str | None, pending: bool, address: str, commune: str) -> dict:
    """Valores de los campos de ubicación de un modelo, desde lo que envió el formulario.

    Lanza `serializers.ValidationError` con el error en `location_token`.
    """
    if token:
        try:
            location = read_token(token, address=address, commune=commune)
        except InvalidLocationToken as exc:
            raise serializers.ValidationError({"location_token": [exc.message]}) from None
        return location.fields()
    if pending:
        return dict(PENDING_FIELDS)
    raise serializers.ValidationError({"location_token": [REQUIRED]})

