"""Cliente de Google Maps Platform: Geocoding API y Route Matrix (Routes API).

Usa solo la biblioteca estándar (`urllib.request`) con un timeout corto. La key
sale de `settings.GOOGLE_MAPS_API_KEY`: si falta o Google no responde, se lanza
`MapsUnavailable` y la aplicación sigue con ubicaciones o kilómetros pendientes.

Es el único módulo que habla con Google; las pruebas lo reemplazan por un doble.
"""

import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from decimal import Decimal

from django.conf import settings

from customers.normalization import normalize_search

from .points import Point

GEOCODE_URL = "https://maps.googleapis.com/maps/api/geocode/json"
MATRIX_URL = "https://routes.googleapis.com/distanceMatrix/v2:computeRouteMatrix"
TIMEOUT_SECONDS = 5
# Límite de Compute Route Matrix para DRIVE sin TRAFFIC_AWARE_OPTIMAL.
MAX_MATRIX_ELEMENTS = 625
# Sin `status` todos los elementos parecerían correctos (documentación de Routes API).
MATRIX_FIELD_MASK = "originIndex,destinationIndex,status,condition,distanceMeters"
# Componentes que, en Chile, traen el nombre de la comuna.
COMMUNE_TYPES = ("locality", "administrative_area_level_3")


class MapsUnavailable(Exception):
    """Google no respondió, respondió con un error o no hay key configurada."""


class GeocodeError(Exception):
    """Google respondió, pero la dirección no sirve: NOT_FOUND u OTHER_COMMUNE."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class GeocodeResult:
    formatted_address: str
    point: Point

    @property
    def latitude(self) -> Decimal:
        return self.point.lat

    @property
    def longitude(self) -> Decimal:
        return self.point.lng


def _key() -> str:
    key = settings.GOOGLE_MAPS_API_KEY
    if not key:
        raise MapsUnavailable("Falta GOOGLE_MAPS_API_KEY.")
    return key


def _open_json(req: urllib.request.Request | str):
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as response:
            return json.load(response)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        # URLError incluye HTTPError; ValueError cubre un JSON inválido.
        raise MapsUnavailable(str(exc)) from exc


# --- Geocoding ---------------------------------------------------------------


def _commune_matches(components: list[dict], commune_name: str) -> bool:
    wanted = normalize_search(commune_name)
    for component in components:
        if set(component.get("types", ())) & set(COMMUNE_TYPES):
            names = (component.get("long_name"), component.get("short_name"))
            if any(normalize_search(name) == wanted for name in names if name):
                return True
    return False


def geocode(address: str, commune_name: str) -> GeocodeResult:
    """Ubica `address` en la comuna `commune_name` ("Temuco", "Padre Las Casas").

    Toma el primer resultado y exige que su comuna (`locality` o
    `administrative_area_level_3`, sin tildes ni mayúsculas) sea la indicada.
    """
    params = urllib.parse.urlencode(
        {
            "address": f"{address}, {commune_name}, Chile",
            "components": "country:CL",
            "region": "cl",
            "language": "es",
            "key": _key(),
        }
    )
    body = _open_json(f"{GEOCODE_URL}?{params}")
    status = body.get("status") if isinstance(body, dict) else None
    if status == "ZERO_RESULTS":
        raise GeocodeError("NOT_FOUND")
    if status != "OK" or not body.get("results"):
        raise MapsUnavailable(f"Geocoding respondió {status}: {body.get('error_message', '')}")

    first = body["results"][0]
    if not _commune_matches(first.get("address_components", []), commune_name):
        raise GeocodeError("OTHER_COMMUNE")
    location = first["geometry"]["location"]
    return GeocodeResult(
        formatted_address=first.get("formatted_address", ""),
        point=Point.of(location["lat"], location["lng"]),
    )


# --- Route Matrix ------------------------------------------------------------


def _waypoint(point: Point) -> dict:
    return {
        "waypoint": {
            "location": {"latLng": {"latitude": float(point.lat), "longitude": float(point.lng)}}
        }
    }


def _chunks(items: list, size: int) -> list[list]:
    return [items[start : start + size] for start in range(0, len(items), size)]


def _matrix_request(origins: list[Point], destinations: list[Point], key: str) -> dict:
    payload = {
        "origins": [_waypoint(p) for p in origins],
        "destinations": [_waypoint(p) for p in destinations],
        "travelMode": "DRIVE",
        # La opción más barata: distancias de manejo sin tráfico.
        "routingPreference": "TRAFFIC_UNAWARE",
    }
    req = urllib.request.Request(
        MATRIX_URL,
        data=json.dumps(payload).encode(),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "X-Goog-Api-Key": key,
            "X-Goog-FieldMask": MATRIX_FIELD_MASK,
        },
    )
    elements = _open_json(req)
    if not isinstance(elements, list):
        raise MapsUnavailable("Route Matrix respondió en un formato inesperado.")
    result: dict[tuple[Point, Point], int] = {}
    for element in elements:
        # En JSON, los valores por defecto (índice 0, código 0) pueden omitirse.
        if element.get("status", {}).get("code", 0) != 0:
            continue
        if element.get("condition") != "ROUTE_EXISTS" or "distanceMeters" not in element:
            continue
        origin = origins[element.get("originIndex", 0)]
        destination = destinations[element.get("destinationIndex", 0)]
        result[(origin, destination)] = int(element["distanceMeters"])
    return result


def route_matrix(origins: list[Point], destinations: list[Point]) -> dict[tuple[Point, Point], int]:
    """Metros de manejo de cada origen a cada destino.

    Divide la consulta en bloques de hasta 625 elementos. Los pares sin ruta
    no aparecen en el resultado.
    """
    if not origins or not destinations:
        return {}
    key = _key()
    result: dict[tuple[Point, Point], int] = {}
    for destination_block in _chunks(destinations, MAX_MATRIX_ELEMENTS):
        origins_per_block = max(1, MAX_MATRIX_ELEMENTS // len(destination_block))
        for origin_block in _chunks(origins, origins_per_block):
            result.update(_matrix_request(origin_block, destination_block, key))
    return result
