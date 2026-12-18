"""Respuestas JSON de las rutas (lista y detalle)."""

from decimal import Decimal

from django.db.models import Count, DecimalField, F, Q, Sum

from geo.models import LocationStatus
from orders.models import Order, OrderStatus

from . import services
from .models import DispatchSettings, Route, RouteStatus

WEIGHT = Sum(
    F("lines__quantity") * F("lines__product__weight_kg"),
    output_field=DecimalField(max_digits=14, decimal_places=2),
)


def _number(value: Decimal | None) -> float | None:
    return None if value is None else float(value)


def _vehicle(vehicle) -> dict | None:
    if vehicle is None:
        return None
    return {
        "id": vehicle.pk,
        "name": vehicle.name,
        "capacity_kg": vehicle.capacity_kg,
        "km_per_liter": _number(vehicle.km_per_liter),
        "is_active": vehicle.is_active,
    }


def _order_summary(order: Order) -> dict:
    return {
        "order_id": order.pk,
        "customer_name": order.customer.name,
        "address": order.address,
        "commune": order.commune,
        "window_from": order.window_from.strftime("%H:%M") if order.window_from else None,
        "window_to": order.window_to.strftime("%H:%M") if order.window_to else None,
    }


def _origin(settings: DispatchSettings) -> dict | None:
    origin = settings.origin
    if origin is None:
        return None
    return {"latitude": f"{origin.lat:f}", "longitude": f"{origin.lng:f}", "address": settings.origin_address}


def allowed_actions(route: Route, blocker) -> list[str]:
    if route.status == RouteStatus.DRAFT:
        actions = ["change_vehicle", "reorder", "add_stops", "remove_stop", "regenerate"]
        if route.distance_m is None:
            actions.append("retry_distance")
        if blocker is None:
            actions.append("start")
        return actions
    if route.status == RouteStatus.IN_PROGRESS:
        return ["record_outcome"]
    return []


def _cost_fields(route: Route, diesel_price: int | None) -> dict:
    cost = services.route_cost(route, diesel_price=diesel_price)
    return {
        "distance_m": route.distance_m,
        "km_per_liter": _number(cost.km_per_liter),
        "diesel_price": cost.diesel_price,
        "cost": cost.cost,
        "collected": cost.collected,
        "difference": cost.difference,
    }


def route_summary(route: Route, diesel_price: int | None) -> dict:
    counts = route.stops.aggregate(
        total=Count("id"),
        pending=Count("id", filter=Q(order__status=OrderStatus.OUT_FOR_DELIVERY)),
        delivered=Count("id", filter=Q(order__status__in=services.DELIVERED_STATUSES)),
    )
    if route.status != RouteStatus.IN_PROGRESS:
        counts["pending"] = 0 if route.status == RouteStatus.FINISHED else counts["total"]
    return {
        "date": route.date.isoformat(),
        "status": route.status,
        "vehicle": _vehicle(route.vehicle),
        "stop_count": counts["total"],
        "pending_count": counts["pending"],
        "delivered_count": counts["delivered"] if route.status != RouteStatus.DRAFT else 0,
        **_cost_fields(route, diesel_price),
    }


def route_list(routes) -> list[dict]:
    diesel_price = DispatchSettings.load().diesel_price
    return [route_summary(route, diesel_price) for route in routes.select_related("vehicle")]


def route_detail(route: Route) -> dict:
    settings = DispatchSettings.load()
    route = Route.objects.select_related("vehicle").get(pk=route.pk)
    stops = list(route.stops.order_by("position").values_list("order_id", flat=True))
    orders = {
        order.pk: order
        for order in Order.objects.with_totals()
        .annotate(weight_kg=WEIGHT)
        .select_related("customer")
        .filter(pk__in=stops)
    }
    ordered = [orders[order_id] for order_id in stops]
    warned = services.window_warning_ids(ordered)
    load = sum((order.weight_kg or Decimal(0) for order in ordered), Decimal(0))
    blocker = services.start_blocker(route) if route.status == RouteStatus.DRAFT else None
    excess = services.excess_kg(load, route.vehicle)

    outside: list[Order] = []
    unlocated: list[Order] = []
    suggested = None
    if route.status == RouteStatus.DRAFT:
        for order in services.confirmed_for(route.date, route).exclude(pk__in=stops).select_related("customer"):
            (outside if order.location_status == LocationStatus.LOCATED else unlocated).append(order)
        suggested = services.suggest_vehicle(load)

    return {
        **route_summary(route, settings.diesel_price),
        "origin": _origin(settings),
        "load_kg": float(load),
        "capacity_kg": route.vehicle.capacity_kg if route.vehicle else None,
        "over_capacity": excess is not None,
        "excess_kg": _number(excess),
        "suggested_vehicle_id": suggested.pk if suggested else None,
        "stops": [
            {
                **_order_summary(order),
                "position": position,
                "customer_phone": order.customer.phone,
                "latitude": f"{order.latitude:f}",
                "longitude": f"{order.longitude:f}",
                "bags": order.bags,
                "weight_kg": float(order.weight_kg or 0),
                "delivery_fee": order.delivery_fee,
                "order_status": order.status,
                "state": services.stop_state(route, order.status),
                "window_warning": order.pk in warned,
            }
            for position, order in enumerate(ordered, start=1)
        ],
        "outside_orders": [_order_summary(order) for order in outside],
        "unlocated_orders": [_order_summary(order) for order in unlocated],
        "start_blocker": None if blocker is None else {"code": blocker[1], "message": blocker[0]},
        "allowed_actions": allowed_actions(route, blocker),
        "started_at": route.started_at,
        "finished_at": route.finished_at,
    }
