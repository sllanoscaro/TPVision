"""Distancias de manejo entre puntos, con caché en `LegDistance`.

`ensure(points)` consulta a Google solo los pares que faltan; `cached(points)`
no consulta a Google. Ambas devuelven una `DistanceTable`.
"""

from collections import defaultdict
from collections.abc import Iterable

from . import google
from .models import LegDistance
from .points import Point


class DistanceTable:
    """Metros de manejo de un punto a otro. Un par desconocido vale `None`."""

    def __init__(self, meters: dict[tuple[Point, Point], int]):
        self.meters = meters

    def __call__(self, origin: Point, destination: Point) -> int | None:
        if origin == destination:
            return 0
        return self.meters.get((origin, destination))

    def route_meters(self, points: list[Point]) -> int | None:
        """Suma de los tramos en el orden dado, o `None` si falta alguno."""
        total = 0
        for origin, destination in zip(points, points[1:]):
            leg = self(origin, destination)
            if leg is None:
                return None
            total += leg
        return total


def _unique(points: Iterable[Point]) -> list[Point]:
    return sorted(set(points))


def _load(points: list[Point]) -> dict[tuple[Point, Point], int]:
    if len(points) < 2:
        return {}
    wanted = set(points)
    lats = {p.lat for p in points}
    rows = LegDistance.objects.filter(from_lat__in=lats, to_lat__in=lats).values_list(
        "from_lat", "from_lng", "to_lat", "to_lng", "meters"
    )
    meters: dict[tuple[Point, Point], int] = {}
    for from_lat, from_lng, to_lat, to_lng, value in rows:
        origin, destination = Point(from_lat, from_lng), Point(to_lat, to_lng)
        if origin in wanted and destination in wanted:
            meters[(origin, destination)] = value
    return meters


def cached(points: Iterable[Point]) -> DistanceTable:
    return DistanceTable(_load(_unique(points)))


def missing_pairs(points: Iterable[Point]) -> list[tuple[Point, Point]]:
    unique = _unique(points)
    known = _load(unique)
    return [(a, b) for a in unique for b in unique if a != b and (a, b) not in known]


def ensure(points: Iterable[Point]) -> DistanceTable:
    """Completa la caché con los pares que faltan entre `points` y la devuelve.

    Lanza `google.MapsUnavailable` si Google no responde; lo ya guardado se
    conserva. Los orígenes que necesitan el mismo conjunto de destinos se
    consultan juntos: la primera vez, una sola matriz con todos los puntos;
    al agregar un punto, solo sus filas y columnas.
    """
    unique = _unique(points)
    meters = _load(unique)
    needed: dict[Point, set[Point]] = defaultdict(set)
    for a in unique:
        for b in unique:
            if a != b and (a, b) not in meters:
                needed[a].add(b)

    groups: dict[frozenset[Point], list[Point]] = defaultdict(list)
    for origin, destinations in needed.items():
        # Incluir el propio origen permite juntar todas las filas de una matriz completa.
        groups[frozenset(destinations | {origin})].append(origin)

    for destinations, origins in sorted(groups.items(), key=lambda item: sorted(item[1])):
        fetched = google.route_matrix(sorted(origins), sorted(destinations))
        new = {
            pair: value
            for pair, value in fetched.items()
            if pair[0] != pair[1] and pair not in meters
        }
        LegDistance.objects.bulk_create(
            [
                LegDistance(
                    from_lat=a.lat, from_lng=a.lng, to_lat=b.lat, to_lng=b.lng, meters=value
                )
                for (a, b), value in new.items()
            ],
            # Dos solicitudes simultáneas pueden traer el mismo par.
            ignore_conflicts=True,
        )
        meters.update(new)
    return DistanceTable(meters)


def has_all(points: Iterable[Point]) -> bool:
    return not missing_pairs(points)

