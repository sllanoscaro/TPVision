"""Reglas de las rutas de despacho: generación, Borrador, inicio, marcas y costo.

- `RouteConflict` (409): la operación no está permitida.
- Los pedidos cambian de estado solo a través de `orders.services.transition()`.
- Google se consulta fuera de las transacciones que bloquean pedidos: primero se
  completa la caché de distancias (`geo.distances.ensure`) y luego, dentro de la
  transacción, se usa la caché (`geo.distances.cached`).
"""

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import DecimalField, F, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from geo import distances, google
from geo.models import LocationStatus
from geo.points import Point, straight_meters
from orders import services as order_services
from orders.models import Order, OrderLine, OrderStatus

from .heuristics import Stop, order_stops, window_warnings
from .models import ACTIVE_ROUTE_STATUSES, DispatchSettings, Route, RouteStatus, RouteStop, Vehicle

S = OrderStatus
DELIVERED_STATUSES = (S.DELIVERED, S.FINALIZED)

ORIGIN_REQUIRED = "Primero configura la dirección de origen de los despachos."
NO_ORDERS = "No hay pedidos confirmados para esa fecha."
ROUTE_EXISTS = "Ya existe una ruta para esa fecha."
NOT_DRAFT = "La ruta ya salió a repartir: su orden y sus paradas ya no cambian."
NOT_IN_PROGRESS = "La ruta no está En curso."
NO_STOPS = "No hay pedidos para repartir."
NO_VEHICLE = "Elige un vehículo para la ruta."
KM_PENDING = "Faltan los kilómetros de la ruta: reintenta calcularlos antes de salir."
VEHICLE_INACTIVE = "El vehículo está desactivado: elige otro o reactívalo en la configuración."


class RouteConflict(Exception):
    def __init__(self, message: str, code: str, **extra):
        super().__init__(message)
        self.message = message
        self.code = code
        self.extra = extra


def _kg(value) -> str:
    """Decimal → "1.234,5" sin ceros sobrantes."""
    text = f"{Decimal(value).normalize():,f}"
    return text.replace(",", "_").replace(".", ",").replace("_", ".")


# --- Carga y vehículo --------------------------------------------------------

WEIGHT = Sum(
    F("quantity") * F("product__weight_kg"),
    output_field=DecimalField(max_digits=14, decimal_places=2),
)


def load_kg(order_ids) -> Decimal:
    """Σ bolsas × peso por bolsa en las líneas de los pedidos."""
    total = OrderLine.objects.filter(order_id__in=list(order_ids)).aggregate(
        total=Coalesce(WEIGHT, Value(Decimal("0")), output_field=DecimalField(max_digits=14, decimal_places=2))
    )["total"]
    return Decimal(total)


def suggest_vehicle(load: Decimal) -> Vehicle | None:
    """El vehículo activo de menor capacidad que lleva la carga; si ninguno alcanza,
    el de mayor capacidad (la ruta queda excedida)."""
    active = list(Vehicle.objects.filter(is_active=True).order_by("capacity_kg", "id"))
    for vehicle in active:
        if vehicle.capacity_kg >= load:
            return vehicle
    return active[-1] if active else None


def excess_kg(load: Decimal, vehicle: Vehicle | None) -> Decimal | None:
    if vehicle is None or load <= vehicle.capacity_kg:
        return None
    return load - vehicle.capacity_kg


# --- Distancias -------------------------------------------------------------


def _origin_or_fail(settings: DispatchSettings) -> Point:
    origin = settings.origin
    if origin is None:
        raise RouteConflict(ORIGIN_REQUIRED, "origin_required")
    return origin


def _prefetch_distances(points) -> bool:
    """Completa la caché antes de abrir la transacción. False si Google no respondió."""
    try:
        distances.ensure(points)
    except google.MapsUnavailable:
        return False
    return True


def _ordering_distance(table: distances.DistanceTable):
    """Distancia de manejo; si falta (Google no respondió), la línea recta, solo para ordenar."""

    def dist(a: Point, b: Point) -> int:
        meters = table(a, b)
        return straight_meters(a, b) if meters is None else meters

    return dist


def _stop_points(route: Route) -> list[Point]:
    return [stop.order.point for stop in route.stops.select_related("order").order_by("position")]


def _route_meters(origin: Point, points: list[Point], *, fetch: bool) -> int | None:
    if not points:
        return 0
    path = [origin, *points, origin]
    if fetch and not _prefetch_distances(path):
        return None
    return distances.cached(path).route_meters(path)


def refresh_distance(route: Route) -> Route:
    """Calcula los km pendientes de una ruta en Borrador (consulta a Google si falta
    algún tramo). Se llama al leer la ruta, fuera de cualquier transacción de pedidos."""
    if route.status != RouteStatus.DRAFT or route.distance_m is not None:
        return route
    origin = DispatchSettings.load().origin
    if origin is None:
        return route
    meters = _route_meters(origin, _stop_points(route), fetch=True)
    if meters is not None:
        Route.objects.filter(pk=route.pk, status=RouteStatus.DRAFT, distance_m__isnull=True).update(
            distance_m=meters
        )
        route.refresh_from_db()
    return route


def _recompute_cached(route: Route) -> None:
    """Km con la caché, sin Google (reordenar, quitar). Si falta un tramo, quedan pendientes."""
    origin = DispatchSettings.load().origin
    route.distance_m = None if origin is None else _route_meters(origin, _stop_points(route), fetch=False)
    route.save(update_fields=["distance_m"])


# --- Pedidos de la fecha -----------------------------------------------------


def _in_other_active_route(route: Route | None):
    others = Route.objects.filter(status__in=ACTIVE_ROUTE_STATUSES)
    if route is not None:
        others = others.exclude(pk=route.pk)
    return others


def confirmed_for(day: date, route: Route | None = None):
    """Pedidos Confirmados de la fecha que no están en otra ruta activa."""
    return (
        Order.objects.filter(status=S.CONFIRMED, delivery_date=day)
        .exclude(route_stops__route__in=_in_other_active_route(route))
        .order_by("id")
    )


def _as_stop(order: Order) -> Stop:
    return Stop(order_id=order.pk, point=order.point, window_from=order.window_from, window_to=order.window_to)


def _write_stops(route: Route, orders: list[Order], start: int = 1) -> None:
    RouteStop.objects.bulk_create(
        RouteStop(route=route, order=order, position=start + index) for index, order in enumerate(orders)
    )


def _fill(route: Route, origin: Point, orders: list[Order]) -> None:
    """Ordena los pedidos ubicados, los guarda como paradas, sugiere el vehículo y
    calcula los km con la caché."""
    located = [order for order in orders if order.location_status == LocationStatus.LOCATED]
    by_id = {order.pk: order for order in located}
    path_points = [origin, *(order.point for order in located)]
    table = distances.cached(path_points)
    ordered = [by_id[stop.order_id] for stop in order_stops(origin, [_as_stop(o) for o in located], _ordering_distance(table))]
    _write_stops(route, ordered)
    route.vehicle = suggest_vehicle(load_kg(by_id))
    route.distance_m = table.route_meters([origin, *(order.point for order in ordered), origin]) if ordered else 0
    route.save(update_fields=["vehicle", "distance_m"])


def _locked_draft(day: date) -> Route:
    route = Route.objects.select_for_update().get(date=day)
    if route.status != RouteStatus.DRAFT:
        raise RouteConflict(NOT_DRAFT, "not_draft")
    return route


def _lock_orders(order_ids) -> list[Order]:
    return list(Order.objects.select_for_update().filter(pk__in=list(order_ids)).order_by("id"))


# --- Generar y regenerar -----------------------------------------------------


def generate(day: date) -> Route:
    settings = DispatchSettings.load()
    origin = _origin_or_fail(settings)
    if Route.objects.filter(date=day).exists():
        raise RouteConflict(ROUTE_EXISTS, "route_exists", date=day.isoformat())
    candidates = list(confirmed_for(day))
    if not candidates:
        raise RouteConflict(NO_ORDERS, "no_orders")
    _prefetch_distances([origin, *(o.point for o in candidates if o.point is not None)])

    with transaction.atomic():
        if Route.objects.select_for_update().filter(date=day).exists():
            raise RouteConflict(ROUTE_EXISTS, "route_exists", date=day.isoformat())
        _lock_orders(o.pk for o in candidates)
        # Se vuelve a leer con los pedidos bloqueados: alguno pudo cambiar.
        orders = list(confirmed_for(day))
        if not orders:
            raise RouteConflict(NO_ORDERS, "no_orders")
        route = Route.objects.create(date=day, status=RouteStatus.DRAFT)
        _fill(route, origin, orders)
    return route


def regenerate(day: date) -> Route:
    """Descarta el orden y los ajustes manuales y vuelve a generar con los Confirmados de la fecha."""
    origin = _origin_or_fail(DispatchSettings.load())
    route = Route.objects.get(date=day)
    _prefetch_distances([origin, *(o.point for o in confirmed_for(day, route) if o.point is not None)])
    with transaction.atomic():
        route = _locked_draft(day)
        _lock_orders(confirmed_for(day, route).values_list("pk", flat=True))
        route.stops.all().delete()
        _fill(route, origin, list(confirmed_for(day, route)))
    return route


# --- Operaciones de Borrador -------------------------------------------------


def set_vehicle(day: date, vehicle_id: int) -> Route:
    with transaction.atomic():
        route = _locked_draft(day)
        vehicle = Vehicle.objects.filter(pk=vehicle_id).first()
        if vehicle is None:
            raise RouteConflict("El vehículo elegido no existe.", "vehicle_not_found")
        if not vehicle.is_active:
            raise RouteConflict(VEHICLE_INACTIVE, "vehicle_inactive")
        load = load_kg(route.stops.values_list("order_id", flat=True))
        if load > vehicle.capacity_kg:
            raise RouteConflict(
                f"La carga ({_kg(load)} kg) excede la capacidad de {vehicle.name} "
                f"({_kg(vehicle.capacity_kg)} kg).",
                "capacity_exceeded",
            )
        route.vehicle = vehicle
        route.save(update_fields=["vehicle"])
    return route


def reorder(day: date, order_ids: list[int]) -> Route:
    """Deja las paradas en el orden indicado. Usa solo la caché: no llama a Google."""
    with transaction.atomic():
        route = _locked_draft(day)
        stops = {stop.order_id: stop for stop in route.stops.all()}
        if sorted(order_ids) != sorted(stops) or len(set(order_ids)) != len(order_ids):
            raise RouteConflict(
                "El orden enviado no coincide con las paradas de la ruta. Recarga la ruta e inténtalo de nuevo.",
                "stale_stops",
            )
        for position, order_id in enumerate(order_ids, start=1):
            stops[order_id].position = position
        # La restricción de posición es diferible: se verifica al confirmar.
        RouteStop.objects.bulk_update(stops.values(), ["position"])
        _recompute_cached(route)
    return route


def add_stops(day: date, order_ids: list[int]) -> Route:
    """Agrega al final pedidos Confirmados de la fecha, ubicados y fuera de otra ruta."""
    origin = _origin_or_fail(DispatchSettings.load())
    route = Route.objects.get(date=day)
    candidates = list(Order.objects.filter(pk__in=order_ids))
    _prefetch_distances([origin, *_stop_points(route), *(o.point for o in candidates if o.point is not None)])
    with transaction.atomic():
        route = _locked_draft(day)
        orders = {order.pk: order for order in _lock_orders(order_ids)}
        eligible = set(confirmed_for(day, route).values_list("pk", flat=True))
        in_route = set(route.stops.values_list("order_id", flat=True))
        to_add = []
        for order_id in dict.fromkeys(order_ids):
            order = orders.get(order_id)
            if order is None or order_id not in eligible or order_id in in_route:
                raise RouteConflict(
                    f"El pedido #{order_id} no se puede agregar: debe estar Confirmado para esta "
                    "fecha y fuera de otra ruta.",
                    "order_not_eligible",
                )
            if order.location_status != LocationStatus.LOCATED:
                raise RouteConflict(
                    f"El pedido #{order_id} tiene la ubicación pendiente: corrige su dirección antes de agregarlo.",
                    "order_unlocated",
                )
            to_add.append(order)
        _write_stops(route, to_add, start=len(in_route) + 1)
        _recompute_cached(route)
    return route


def _compact(route: Route) -> None:
    stops = list(route.stops.order_by("position"))
    for position, stop in enumerate(stops, start=1):
        stop.position = position
    RouteStop.objects.bulk_update(stops, ["position"])


def remove_stop(day: date, order_id: int) -> Route:
    """Quita la parada; el pedido sigue Confirmado y aparece fuera de la ruta."""
    with transaction.atomic():
        route = _locked_draft(day)
        deleted, _ = route.stops.filter(order_id=order_id).delete()
        if not deleted:
            raise RouteConflict("Ese pedido no está en la ruta.", "stop_not_found")
        _compact(route)
        _recompute_cached(route)
    return route


# --- Inicio, marcas y término ------------------------------------------------


def start_blocker(route: Route) -> tuple[str, str] | None:
    """Motivo (mensaje, código) por el que la ruta en Borrador no puede iniciarse."""
    order_ids = list(route.stops.values_list("order_id", flat=True))
    if not order_ids:
        return NO_STOPS, "no_stops"
    if route.vehicle is None:
        return NO_VEHICLE, "no_vehicle"
    if not route.vehicle.is_active:
        return VEHICLE_INACTIVE, "vehicle_inactive"
    load = load_kg(order_ids)
    excess = excess_kg(load, route.vehicle)
    if excess is not None:
        return (
            f"La carga excede en {_kg(excess)} kg la capacidad de {route.vehicle.name}: "
            "revisa las cantidades o quita pedidos.",
            "over_capacity",
        )
    if route.distance_m is None:
        return KM_PENDING, "km_pending"
    return None


def start(day: date) -> Route:
    """Pasa todos los pedidos a En reparto (con su historial) y la ruta a En curso."""
    with transaction.atomic():
        route = _locked_draft(day)
        blocker = start_blocker(route)
        if blocker is not None:
            raise RouteConflict(*blocker)
        # Primero la ruta: así la señal de cada pedido la ve En curso y no lo saca de un Borrador.
        route.status = RouteStatus.IN_PROGRESS
        route.started_at = timezone.now()
        route.save(update_fields=["status", "started_at"])
        for order_id in route.stops.order_by("position").values_list("order_id", flat=True):
            order_services.transition(order_id, S.OUT_FOR_DELIVERY)
    return route


def record_outcome(day: date, order_id: int, delivered: bool) -> Route:
    """Marca una parada: el pedido pasa a Entregado o a Reprogramado. La ruta termina
    sola (señal `order_changed`) cuando ya no quedan pedidos En reparto."""
    with transaction.atomic():
        route = Route.objects.select_for_update().get(date=day)
        if route.status != RouteStatus.IN_PROGRESS:
            raise RouteConflict(NOT_IN_PROGRESS, "not_in_progress")
        if not route.stops.filter(order_id=order_id).exists():
            raise RouteConflict("Ese pedido no está en la ruta.", "stop_not_found")
        order_services.transition(order_id, S.DELIVERED if delivered else S.RESCHEDULED)
    route.refresh_from_db()
    return route


def finish_if_done(route: Route) -> None:
    """Una ruta En curso termina cuando ninguno de sus pedidos sigue En reparto.
    Congela el rendimiento, el precio del diésel y el costo."""
    if route.status != RouteStatus.IN_PROGRESS:
        return
    if route.stops.filter(order__status=S.OUT_FOR_DELIVERY).exists():
        return
    route.frozen_km_per_liter = route.vehicle.km_per_liter if route.vehicle else None
    route.frozen_diesel_price = DispatchSettings.load().diesel_price
    route.frozen_cost = fuel_cost(route.distance_m, route.frozen_km_per_liter, route.frozen_diesel_price)
    route.status = RouteStatus.FINISHED
    route.finished_at = timezone.now()
    route.save(
        update_fields=["status", "finished_at", "frozen_km_per_liter", "frozen_diesel_price", "frozen_cost"]
    )


def on_order_changed(order: Order, fields) -> None:
    """Efectos de un cambio de pedido en sus rutas activas (ver orders.signals)."""
    stops = RouteStop.objects.filter(order=order, route__status__in=ACTIVE_ROUTE_STATUSES).select_related("route")
    for stop in stops:
        route = Route.objects.select_for_update().get(pk=stop.route_id)
        if route.status == RouteStatus.DRAFT:
            still_fits = (
                order.status == S.CONFIRMED
                and order.delivery_date == route.date
                and order.location_status == LocationStatus.LOCATED
            )
            if not still_fits:
                stop.delete()
                _compact(route)
            if not still_fits or set(fields) & {"latitude", "longitude"}:
                # Los km se recalculan al leer la ruta, fuera de esta transacción.
                route.distance_m = None
                route.save(update_fields=["distance_m"])
        elif route.status == RouteStatus.IN_PROGRESS:
            finish_if_done(route)


# --- Costo -------------------------------------------------------------------


def fuel_cost(distance_m: int | None, km_per_liter: Decimal | None, diesel_price: int | None) -> int | None:
    """km ÷ rendimiento × precio del litro, redondeado a pesos enteros."""
    if distance_m is None or not km_per_liter or not diesel_price:
        return None
    cost = Decimal(distance_m) / 1000 / Decimal(km_per_liter) * diesel_price
    return int(cost.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


@dataclass(frozen=True)
class RouteCost:
    km_per_liter: Decimal | None
    diesel_price: int | None
    cost: int | None
    collected: int
    difference: int | None


def stop_state(route: Route, order_status: str) -> str:
    """PLANNED (Borrador), PENDING (En reparto), DELIVERED o NOT_DELIVERED."""
    if route.status == RouteStatus.DRAFT:
        return "PLANNED"
    if order_status in DELIVERED_STATUSES:
        return "DELIVERED"
    if route.status == RouteStatus.IN_PROGRESS and order_status == S.OUT_FOR_DELIVERY:
        return "PENDING"
    return "NOT_DELIVERED"


def route_cost(route: Route, *, diesel_price: int | None = None) -> RouteCost:
    """Costo de combustible (congelado si la ruta terminó), lo cobrado en cargos por
    despacho de los pedidos entregados en ella y la diferencia."""
    collected = (
        route.stops.filter(order__status__in=DELIVERED_STATUSES).aggregate(total=Sum("order__delivery_fee"))["total"]
        if route.status != RouteStatus.DRAFT
        else None
    ) or 0
    if route.status == RouteStatus.FINISHED:
        km_per_liter, price, cost = route.frozen_km_per_liter, route.frozen_diesel_price, route.frozen_cost
    else:
        km_per_liter = route.vehicle.km_per_liter if route.vehicle else None
        price = diesel_price if diesel_price is not None else DispatchSettings.load().diesel_price
        cost = fuel_cost(route.distance_m, km_per_liter, price)
    difference = None if cost is None else collected - cost
    return RouteCost(km_per_liter, price, cost, collected, difference)


def window_warning_ids(stops: list[Order]) -> set[int]:
    return window_warnings([_as_stop(order) for order in stops])
