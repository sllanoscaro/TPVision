"""Generación y detalle de la ruta (tarea 5.3, spec `delivery-routes`)."""

from datetime import date

import pytest

from dispatch.models import DispatchSettings, Route, RouteStatus, RouteStop
from orders.models import OrderStatus

from .conftest import DAY, EVENING, MORNING, ORIGIN, order_ids, url

ROUTES = "/api/routes/"


def generate(api, day: date = DAY):
    return api.post(ROUTES, {"date": day.isoformat()}, format="json")


def test_generar_la_ruta_de_mañana(api, maps, dispatch_settings, kia, make_order):
    orders = [make_order(f"-38.{740 + i * 5},-72.600000", name=f"C{i}", bags=2) for i in range(5)]

    response = generate(api)

    assert response.status_code == 201
    body = response.json()
    assert (body["date"], body["status"]) == ("2026-12-12", "DRAFT")
    assert sorted(order_ids(body)) == sorted(o.pk for o in orders)
    assert [stop["position"] for stop in body["stops"]] == [1, 2, 3, 4, 5]
    assert all(stop["state"] == "PLANNED" for stop in body["stops"])
    assert body["allowed_actions"] == ["change_vehicle", "reorder", "add_stops", "remove_stop", "regenerate", "start"]
    assert body["origin"] == {"latitude": "-38.730000", "longitude": "-72.600000", "address": "Las Encinas 220"}


def test_solo_confirmados_de_la_fecha(api, maps, dispatch_settings, kia, make_order):
    confirmed = make_order()
    make_order(status=OrderStatus.PENDING)
    make_order(day=date(2026, 12, 13))

    assert order_ids(generate(api).json()) == [confirmed.pk]


def test_pedido_en_otra_ruta_activa_no_entra(api, maps, dispatch_settings, kia, make_order):
    free = make_order()
    taken = make_order()
    other = Route.objects.create(date=date(2026, 12, 11), status=RouteStatus.DRAFT)
    RouteStop.objects.create(route=other, order=taken, position=1)

    assert order_ids(generate(api).json()) == [free.pk]


def test_pedido_de_una_ruta_terminada_puede_entrar_en_otra(api, maps, dispatch_settings, kia, make_order):
    order = make_order()
    finished = Route.objects.create(date=date(2026, 12, 10), status=RouteStatus.FINISHED)
    RouteStop.objects.create(route=finished, order=order, position=1)

    assert order_ids(generate(api).json()) == [order.pk]


def test_orden_por_franja_y_cercanía(api, maps, dispatch_settings, kia, make_order):
    near_late = make_order("-38.731000,-72.600000", window=EVENING, name="Cerca")
    far_early = make_order("-38.790000,-72.600000", window=MORNING, name="Lejos")

    body = generate(api).json()

    assert order_ids(body) == [far_early.pk, near_late.pk]
    assert [stop["window_warning"] for stop in body["stops"]] == [False, False]


def test_fecha_sin_pedidos(api, maps, dispatch_settings, kia):
    response = generate(api)

    assert response.status_code == 409
    assert response.json() == {"detail": "No hay pedidos confirmados para esa fecha.", "code": "no_orders"}
    assert not Route.objects.exists()


def test_ruta_ya_existente(api, maps, dispatch_settings, kia, make_order):
    make_order()
    generate(api)

    response = generate(api)

    assert response.status_code == 409
    assert response.json()["code"] == "route_exists"
    assert response.json()["date"] == "2026-12-12"
    assert Route.objects.count() == 1


def test_origen_sin_configurar(api, maps, kia, make_order):
    make_order()
    DispatchSettings.load()

    response = generate(api)

    assert response.status_code == 409
    assert response.json()["code"] == "origin_required"
    assert "configura la dirección de origen" in response.json()["detail"]


def test_pedido_con_dirección_sin_ubicar(api, maps, dispatch_settings, kia, make_order):
    located = make_order()
    pending = make_order(None, name="Sin ubicar")

    body = generate(api).json()

    assert order_ids(body) == [located.pk]
    assert [item["order_id"] for item in body["unlocated_orders"]] == [pending.pk]
    assert body["unlocated_orders"][0]["customer_name"] == "Sin ubicar"


def test_solo_pedidos_sin_ubicar_genera_una_ruta_vacía(api, maps, dispatch_settings, kia, make_order):
    make_order(None)

    body = generate(api).json()

    assert body["stops"] == []
    assert body["start_blocker"]["code"] == "no_stops"
    assert len(body["unlocated_orders"]) == 1


def test_detalle(api, maps, dispatch_settings, kia, make_order):
    order = make_order(name="María José Pérez", bags=10)
    generate(api)

    body = api.get(url()).json()

    stop = body["stops"][0]
    assert stop == {
        "order_id": order.pk,
        "customer_name": "María José Pérez",
        "customer_phone": order.customer.phone,
        "address": order.address,
        "commune": "TEMUCO",
        "window_from": "10:00",
        "window_to": "13:00",
        "position": 1,
        "latitude": "-38.740000",
        "longitude": "-72.600000",
        "bags": 10,
        "weight_kg": 150.0,
        "delivery_fee": 2000,
        "order_status": "CONFIRMED",
        "state": "PLANNED",
        "window_warning": False,
    }
    assert body["vehicle"]["name"] == "Kia Sorento 2013"
    assert (body["stop_count"], body["pending_count"]) == (1, 1)


def test_detalle_de_una_fecha_sin_ruta(api):
    assert api.get(url()).status_code == 404
    assert api.get("/api/routes/2026-13-45/").status_code == 400
    assert api.get("/api/routes/mañana/").status_code == 404


def test_lista(api, maps, dispatch_settings, kia, make_order):
    make_order()
    generate(api)
    make_order(day=date(2026, 12, 13))
    generate(api, date(2026, 12, 13))

    body = api.get(ROUTES).json()

    assert [item["date"] for item in body] == ["2026-12-13", "2026-12-12"]
    assert set(body[0]) == {
        "date",
        "status",
        "vehicle",
        "stop_count",
        "pending_count",
        "delivered_count",
        "distance_m",
        "km_per_liter",
        "diesel_price",
        "cost",
        "collected",
        "difference",
    }


@pytest.mark.parametrize("bad", [{}, {"date": "12-12-2026"}, {"date": None}])
def test_fecha_inválida(api, dispatch_settings, bad):
    response = api.post(ROUTES, bad, format="json")

    assert response.status_code == 400
    assert "date" in response.json()


@pytest.mark.parametrize(
    "method, path",
    [
        ("get", ROUTES),
        ("post", ROUTES),
        ("get", url()),
        ("patch", url()),
        ("post", url(suffix="stops/")),
        ("delete", url(suffix="stops/1/")),
        ("post", url(suffix="stops/1/outcome/")),
        ("post", url(suffix="regenerate/")),
        ("post", url(suffix="start/")),
    ],
)
def test_acceso(anon_api, forbidden_api, method, path):
    assert getattr(anon_api, method)(path, {}, format="json").status_code == 401
    assert getattr(forbidden_api, method)(path, {}, format="json").status_code == 403


def test_origen_usado(dispatch_settings):
    assert dispatch_settings.origin == ORIGIN
