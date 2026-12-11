"""Coordenadas como `Decimal(9,6)`: unos 10 cm de precisión y comparación exacta."""

import math
from decimal import ROUND_HALF_EVEN, Decimal
from typing import NamedTuple

SIX_PLACES = Decimal("0.000001")


def coordinate(value) -> Decimal:
    """Número de Google (float o texto) llevado a seis decimales."""
    return Decimal(str(value)).quantize(SIX_PLACES, rounding=ROUND_HALF_EVEN)


class Point(NamedTuple):
    lat: Decimal
    lng: Decimal

    @classmethod
    def of(cls, lat, lng) -> "Point":
        return cls(coordinate(lat), coordinate(lng))

    def text(self) -> str:
        """"-38.739000,-72.598000", el formato que aceptan Maps URLs."""
        return f"{self.lat:f},{self.lng:f}"


EARTH_RADIUS_M = 6_371_000


def straight_meters(a: Point, b: Point) -> int:
    """Distancia en línea recta (haversine). Solo sirve para ordenar paradas
    cuando Google no responde; los kilómetros de una ruta son siempre de manejo."""
    lat1, lng1, lat2, lng2 = map(math.radians, (float(a.lat), float(a.lng), float(b.lat), float(b.lng)))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2
    return round(2 * EARTH_RADIUS_M * math.asin(math.sqrt(h)))
