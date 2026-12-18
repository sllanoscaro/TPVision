"""Orden de las paradas: funciones puras, sin base de datos ni red.

1. Las paradas se agrupan por franja horaria (inicio, término) y los grupos se
   recorren de la hora de inicio más temprana a la más tardía. Las franjas que
   se solapan no se fusionan: se ordenan por su inicio.
2. Dentro de cada grupo, desde el origen o desde la última parada del grupo
   anterior, se va siempre a la parada más cercana por distancia de manejo
   (vecino más cercano). Un empate se resuelve por el id del pedido, así el
   resultado es siempre el mismo con los mismos datos.
"""

import math
from collections.abc import Callable, Hashable, Sequence
from dataclasses import dataclass
from datetime import time
from itertools import groupby


@dataclass(frozen=True)
class Stop:
    order_id: int
    point: Hashable
    window_from: time
    window_to: time

    @property
    def window(self) -> tuple[time, time]:
        return (self.window_from, self.window_to)


# Metros de manejo de un punto a otro; None si se desconocen.
Distance = Callable[[Hashable, Hashable], int | float | None]


def order_stops(origin: Hashable, stops: Sequence[Stop], dist: Distance) -> list[Stop]:
    def key(stop: Stop):
        meters = dist(current, stop.point)
        return (math.inf if meters is None else meters, stop.order_id)

    result: list[Stop] = []
    current = origin
    by_window = sorted(stops, key=lambda stop: (stop.window, stop.order_id))
    for _, group in groupby(by_window, key=lambda stop: stop.window):
        pending = list(group)
        while pending:
            nearest = min(pending, key=key)
            pending.remove(nearest)
            result.append(nearest)
            current = nearest.point
    return result


def window_warnings(stops: Sequence[Stop]) -> set[int]:
    """Ids de los pedidos cuya parada rompe el orden de las franjas.

    Si una parada va antes que otra con hora de inicio más temprana, ambas
    llevan el aviso. Es una comparación de posiciones, sin tiempos estimados.
    """
    warned: set[int] = set()
    for index, earlier in enumerate(stops):
        for later in stops[index + 1 :]:
            if earlier.window_from > later.window_from:
                warned.update((earlier.order_id, later.order_id))
    return warned
