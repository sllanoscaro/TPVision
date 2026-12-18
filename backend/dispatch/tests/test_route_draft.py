"""Operaciones de una ruta en Borrador (tarea 5.4)."""

from decimal import Decimal

import pytest

from dispatch.models import Route, RouteStatus
from orders.models import Order, OrderStatus

from .conftest import DAY, EVENING, MORNING, ORIGIN, order_ids, url


@pytest.fixture
def route_of(api, maps, dispatch_settings, kia, mighty):
    def _generate():
        response = api.post("/api/routes/", {"date": DAY.isoformat()}, format="json")
        assert response.status_code == 201, response.json()
        return response.json()

    return _generate


@pytest.fixture
def four_stops(make_order, route_of):
    """Cuatro paradas en la misma franja, en línea desde el origen."""
    orders = [make_order(f"-38.{740 + i * 10},-72.600000", name=f"C{i + 1}", bags=2) for i in range(4)]
    body = route_of()
    assert order_ids(body) == [o.pk for o in orders]
    return orders


# --- Vehículo ----------------------------------------------------------------


def test_cambiar_al_vehículo_grande(api, make_order, route_of, kia, mighty, make_product):
    make_order(product=make_product(weight_kg=Decimal("20")), bags=19)  # 380 kg
    assert route_of()["vehicle"]["id"] == kia.pk

    response = api.patch(url(), {"vehicle": mighty.pk}, format="json")

    assert response.status_code == 200
    assert response.json()["vehicle"]["id"] == mighty.pk
    assert response.json()["suggested_vehicle_id"] == kia.pk


def test_vehículo_sin_capacidad_suficiente(api, make_order, route_of, kia, mighty, make_product):
    make_order(product=make_product(weight_kg=Decimal("20")), bags=26)  # 520 kg
    route_of()

    response = api.patch(url(), {"vehicle": kia.pk}, format="json")

    assert response.status_code == 409
    assert response.json() == {
        "detail": "La carga (520 kg) excede la capacidad de Kia Sorento 2013 (450 kg).",
        "code": "capacity_exceeded",
    }
    assert Route.objects.get(date=DAY).vehicle_id == mighty.pk


def test_vehículo_desactivado_no_se_elige(api, make_order, route_of, kia, mighty):
    make_order(bags=2)
    route_of()
    mighty.is_active = False
    mighty.save()

    response = api.patch(url(), {"vehicle": mighty.pk}, format="json")

    assert response.status_code == 409
    assert response.json()["code"] == "vehicle_inactive"


def test_patch_exige_vehículo_u_orden(api, make_order, route_of):
    make_order(bags=2)
    route_of()

    assert api.patch(url(), {}, format="json").status_code == 400
    assert api.patch(url(), {"vehicle": 1, "stop_order": []}, format="json").status_code == 400


# --- Reordenar ---------------------------------------------------------------


def test_calle_cortada_reordena_sin_avisos(api, maps, four_stops):
    first, second, third, fourth = (o.pk for o in four_stops)
    maps.matrix_calls.clear()

    response = api.patch(url(), {"stop_order": [first, fourth, second, third]}, format="json")

    assert response.status_code == 200
    body = response.json()
    assert order_ids(body) == [first, fourth, second, third]
    assert [stop["position"] for stop in body["stops"]] == [1, 2, 3, 4]
    assert not any(stop["window_warning"] for stop in body["stops"])
    assert maps.matrix_calls == []
    assert maps.geocode_calls == []


def test_reordenar_recalcula_los_km_con_el_regreso_al_origen(api, maps, four_stops):
    points = [ORIGIN, *(o.point for o in four_stops)]
    a, b, c, d = points[1:]
    before = api.get(url()).json()["distance_m"]

    body = api.patch(url(), {"stop_order": [o.pk for o in reversed(four_stops)]}, format="json").json()

    expected = sum(maps.distance(x, y) for x, y in zip([ORIGIN, d, c, b, a], [d, c, b, a, ORIGIN]))
    assert body["distance_m"] == expected
    assert before == sum(maps.distance(x, y) for x, y in zip([ORIGIN, a, b, c, d], [a, b, c, d, ORIGIN]))


def test_orden_que_rompe_una_franja_avisa_en_ambas_paradas(api, make_order, route_of):
    morning = make_order("-38.790000,-72.600000", window=MORNING, bags=2)
    evening = make_order("-38.731000,-72.600000", window=EVENING, bags=2)
    assert order_ids(route_of()) == [morning.pk, evening.pk]

    body = api.patch(url(), {"stop_order": [evening.pk, morning.pk]}, format="json").json()

    assert order_ids(body) == [evening.pk, morning.pk]
    assert [stop["window_warning"] for stop in body["stops"]] == [True, True]


@pytest.mark.parametrize("change", ["missing", "extra", "repeated"])
def test_orden_desactualizado(api, four_stops, make_order, change):
    ids = [o.pk for o in four_stops]
    sent = {"missing": ids[:3], "extra": [*ids, 999_999], "repeated": [ids[0], *ids[:3]]}[change]

    response = api.patch(url(), {"stop_order": sent}, format="json")

    assert response.status_code == 409
    assert response.json()["code"] == "stale_stops"


# --- Agregar, quitar y regenerar ---------------------------------------------


def test_pedido_confirmado_más_tarde_queda_fuera_y_se_agrega_al_final(api, maps, four_stops, make_order):
    late = make_order("-38.735000,-72.600000", name="Tarde", bags=2)

    body = api.get(url()).json()
    assert order_ids(body) == [o.pk for o in four_stops]
    assert [item["order_id"] for item in body["outside_orders"]] == [late.pk]

    added = api.post(url(suffix="stops/"), {"order_ids": [late.pk]}, format="json")

    assert added.status_code == 200
    body = added.json()
    assert order_ids(body) == [*(o.pk for o in four_stops), late.pk]
    assert body["outside_orders"] == []
    assert body["distance_m"] is not None


@pytest.mark.parametrize("kind", ["pending", "other_day", "unlocated", "already"])
def test_no_se_agrega_un_pedido_que_no_corresponde(api, four_stops, make_order, kind):
    from datetime import date

    order = {
        "pending": lambda: make_order(status=OrderStatus.PENDING),
        "other_day": lambda: make_order(day=date(2026, 12, 20)),
        "unlocated": lambda: make_order(None),
        "already": lambda: four_stops[0],
    }[kind]()

    response = api.post(url(suffix="stops/"), {"order_ids": [order.pk]}, format="json")

    assert response.status_code == 409
    assert response.json()["code"] == ("order_unlocated" if kind == "unlocated" else "order_not_eligible")
    assert len(api.get(url()).json()["stops"]) == 4


def test_quitar_una_parada(api, maps, four_stops):
    removed = four_stops[1]
    maps.matrix_calls.clear()

    response = api.delete(url(suffix=f"stops/{removed.pk}/"))

    assert response.status_code == 200
    body = response.json()
    assert order_ids(body) == [four_stops[0].pk, four_stops[2].pk, four_stops[3].pk]
    assert [stop["position"] for stop in body["stops"]] == [1, 2, 3]
    assert [item["order_id"] for item in body["outside_orders"]] == [removed.pk]
    assert Order.objects.get(pk=removed.pk).status == OrderStatus.CONFIRMED
    assert body["distance_m"] is not None
    assert maps.matrix_calls == []


def test_quitar_un_pedido_que_no_está(api, four_stops):
    assert api.delete(url(suffix="stops/999999/")).json()["code"] == "stop_not_found"


def test_regenerar_reemplaza_el_orden_manual(api, four_stops, make_order):
    ids = [o.pk for o in four_stops]
    api.patch(url(), {"stop_order": list(reversed(ids))}, format="json")
    api.delete(url(suffix=f"stops/{ids[0]}/"))
    late = make_order("-38.735000,-72.600000", bags=2)

    response = api.post(url(suffix="regenerate/"))

    assert response.status_code == 200
    body = response.json()
    # Vuelve a tomar todos los Confirmados de la fecha y los ordena desde el origen.
    assert order_ids(body) == [late.pk, *ids]
    assert body["outside_orders"] == []


def test_operaciones_solo_en_borrador(api, four_stops):
    Route.objects.filter(date=DAY).update(status=RouteStatus.IN_PROGRESS)
    ids = [o.pk for o in four_stops]

    responses = [
        api.patch(url(), {"stop_order": list(reversed(ids))}, format="json"),
        api.post(url(suffix="stops/"), {"order_ids": ids[:1]}, format="json"),
        api.delete(url(suffix=f"stops/{ids[0]}/")),
        api.post(url(suffix="regenerate/")),
        api.post(url(suffix="start/")),
    ]

    assert [r.status_code for r in responses] == [409] * 5
    assert {r.json()["code"] for r in responses} == {"not_draft"}
