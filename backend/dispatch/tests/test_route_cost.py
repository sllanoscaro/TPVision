"""Costo de combustible, lo cobrado y la diferencia (tarea 5.7)."""

from datetime import date
from decimal import Decimal

import pytest

from dispatch import services
from dispatch.models import DispatchSettings, Route

from .conftest import DAY, ORIGIN, url

ROUTES = "/api/routes/"


@pytest.fixture
def two_stops(api, maps, dispatch_settings, kia, make_order):
    """Dos paradas; los tramos suman `total_m` metros con el regreso al origen."""

    def _make(total_m: int, fees=(2000, 2000)):
        a = make_order("-38.740000,-72.600000", bags=2, delivery_fee=fees[0], name="A")
        b = make_order("-38.760000,-72.600000", bags=2, delivery_fee=fees[1], name="B")
        pa, pb = a.point, b.point
        maps.meters.update(
            {
                (ORIGIN, pa): 10_000,
                (ORIGIN, pb): 20_000,
                (pa, pb): 5_000,
                (pb, pa): 5_000,
                (pa, ORIGIN): 10_000,
                (pb, ORIGIN): total_m - 15_000,
            }
        )
        body = api.post(ROUTES, {"date": DAY.isoformat()}, format="json").json()
        assert body["distance_m"] == total_m
        return a, b

    return _make


def finish(api, delivered: dict) -> dict:
    api.post(url(suffix="start/"))
    body = None
    for order, ok in delivered.items():
        body = api.post(url(suffix=f"stops/{order.pk}/outcome/"), {"delivered": ok}, format="json").json()
    return body


@pytest.mark.parametrize(
    "meters, km_per_liter, price, expected",
    [
        (38_400, "10", 1000, 3840),
        (52_000, "10", 1000, 5200),
        (10_000, "7", 1000, 1429),  # 1.428,57 → se redondea
        (None, "10", 1000, None),
        (10_000, None, 1000, None),
        (10_000, "10", None, None),
    ],
)
def test_fuel_cost(meters, km_per_liter, price, expected):
    kpl = Decimal(km_per_liter) if km_per_liter else None
    assert services.fuel_cost(meters, kpl, price) == expected


def test_cálculo_del_costo(api, two_stops):
    two_stops(38_400)

    body = api.get(url()).json()

    assert (body["distance_m"], body["km_per_liter"], body["diesel_price"], body["cost"]) == (38_400, 10.0, 1000, 3840)
    assert (body["collected"], body["difference"]) == (0, -3840)


def test_despacho_a_pérdida(api, two_stops):
    a, b = two_stops(52_000)

    body = finish(api, {a: True, b: True})

    assert body["status"] == "FINISHED"
    assert (body["cost"], body["collected"], body["difference"]) == (5200, 4000, -1200)


def test_pedido_no_entregado_no_suma_a_lo_cobrado(api, two_stops):
    a, b = two_stops(38_400, fees=(3000, 2000))

    body = finish(api, {a: True, b: False})

    assert (body["collected"], body["difference"]) == (3000, 3000 - 3840)


def test_costo_congelado_al_subir_el_diésel(api, two_stops, kia):
    a, b = two_stops(38_400)
    finish(api, {a: True, b: True})

    assert api.put("/api/settings/dispatch/", {"diesel_price": 1100}, format="json").status_code == 200
    kia.km_per_liter = Decimal("8")
    kia.save()

    body = api.get(url()).json()
    assert (body["cost"], body["diesel_price"], body["km_per_liter"]) == (3840, 1000, 10.0)
    listed = api.get(ROUTES).json()[0]
    assert (listed["cost"], listed["collected"], listed["difference"]) == (3840, 4000, 160)


def test_subida_del_diésel_aplica_a_rutas_no_terminadas(api, two_stops):
    two_stops(38_400)

    api.put("/api/settings/dispatch/", {"diesel_price": 1100}, format="json")

    assert api.get(url()).json()["cost"] == 4224


def test_ruta_en_curso_usa_el_precio_vigente(api, two_stops):
    two_stops(38_400)
    api.post(url(suffix="start/"))
    settings = DispatchSettings.load()
    settings.diesel_price = 1100
    settings.save()

    assert api.get(url()).json()["cost"] == 4224
    assert Route.objects.get(date=DAY).frozen_cost is None


def test_lista_con_costo_cobrado_y_diferencia(api, two_stops, make_order):
    a, b = two_stops(52_000)
    finish(api, {a: True, b: True})

    (item,) = api.get(ROUTES).json()

    assert item == {
        "date": "2026-12-12",
        "status": "FINISHED",
        "vehicle": {"id": item["vehicle"]["id"], "name": "Kia Sorento 2013", "capacity_kg": 450, "km_per_liter": 10.0, "is_active": True},
        "stop_count": 2,
        "pending_count": 0,
        "delivered_count": 2,
        "distance_m": 52_000,
        "km_per_liter": 10.0,
        "diesel_price": 1000,
        "cost": 5200,
        "collected": 4000,
        "difference": -1200,
    }


def test_sin_precio_del_diésel_el_costo_queda_pendiente(api, two_stops):
    two_stops(38_400)
    DispatchSettings.objects.update(diesel_price=None)

    body = api.get(url()).json()
    assert (body["cost"], body["difference"]) == (None, None)
    assert date.fromisoformat(body["date"]) == DAY
