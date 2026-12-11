"""Carga, sugerencia de vehículo, exceso y kilómetros (tarea 5.2)."""

from datetime import date
from decimal import Decimal

import pytest
from django.db import IntegrityError, connection, transaction
from django.db.models import ProtectedError

from dispatch import services
from dispatch.models import Route, RouteStop
from geo.points import Point

from .conftest import DAY, ORIGIN, url


def test_carga_con_dos_productos(api, maps, dispatch_settings, kia, make_order, sack18):
    first = make_order(bags=10)
    second = make_order("-38.750000,-72.600000", product=sack18, bags=4)

    assert services.load_kg([first.pk, second.pk]) == Decimal("222")
    body = api.post("/api/routes/", {"date": DAY.isoformat()}, format="json").json()
    assert body["load_kg"] == 222
    assert body["capacity_kg"] == 450
    assert body["over_capacity"] is False


def test_carga_con_varias_líneas_por_pedido(dispatch_settings, make_order, sack15, sack18):
    order = make_order(lines=[{"product": sack15, "quantity": 2}, {"product": sack18, "quantity": 1}])

    assert services.load_kg([order.pk]) == Decimal("48")


def test_carga_liviana_sugiere_el_vehículo_chico(kia, mighty):
    assert services.suggest_vehicle(Decimal("380")) == kia


def test_carga_sobre_el_vehículo_chico_sugiere_el_grande(kia, mighty):
    assert services.suggest_vehicle(Decimal("520")) == mighty


def test_vehículo_desactivado_no_se_sugiere(kia, mighty):
    kia.is_active = False
    kia.save()

    assert services.suggest_vehicle(Decimal("380")) == mighty


def test_sin_vehículos(db):
    assert services.suggest_vehicle(Decimal("10")) is None


@pytest.mark.parametrize("bags, expected", [(19, "kia"), (26, "mighty")])
def test_sugerencia_al_generar(api, maps, dispatch_settings, kia, mighty, make_order, make_product, bags, expected):
    # 19 × 20 kg = 380 kg; 26 × 20 kg = 520 kg.
    make_order(product=make_product(weight_kg=Decimal("20")), bags=bags)

    body = api.post("/api/routes/", {"date": DAY.isoformat()}, format="json").json()

    vehicle = {"kia": kia, "mighty": mighty}[expected]
    assert body["vehicle"]["id"] == vehicle.pk
    assert body["suggested_vehicle_id"] == vehicle.pk


def test_carga_que_excede_a_todos_los_vehículos(api, maps, dispatch_settings, kia, mighty, make_order, make_product):
    # Error de tipeo: 600 bolsas de 15 kg, más otro pedido de 200 kg = 9.200 kg.
    make_order(bags=600)
    make_order("-38.750000,-72.600000", product=make_product(weight_kg=Decimal("20")), bags=10)

    body = api.post("/api/routes/", {"date": DAY.isoformat()}, format="json").json()

    assert body["load_kg"] == 9200
    assert body["vehicle"]["id"] == mighty.pk
    assert (body["over_capacity"], body["excess_kg"]) == (True, 2450)
    assert body["start_blocker"]["code"] == "over_capacity"
    assert "excede en 2.450 kg" in body["start_blocker"]["message"]
    assert "start" not in body["allowed_actions"]
    assert len(body["stops"]) == 2  # No quita pedidos por su cuenta.


def test_km_suman_los_tramos_con_regreso_al_origen(api, maps, dispatch_settings, kia, make_order):
    a = make_order("-38.740000,-72.600000", name="A")
    b = make_order("-38.760000,-72.600000", name="B")
    pa, pb = a.point, b.point
    maps.meters.update({(ORIGIN, pa): 1000, (pa, pb): 2500, (pb, ORIGIN): 3100})

    body = api.post("/api/routes/", {"date": DAY.isoformat()}, format="json").json()

    assert [stop["order_id"] for stop in body["stops"]] == [a.pk, b.pk]
    assert body["distance_m"] == 6600


def test_google_no_responde_deja_los_km_pendientes(api, maps, dispatch_settings, kia, make_order):
    make_order("-38.740000,-72.600000")
    make_order("-38.760000,-72.600000")
    maps.down = True

    created = api.post("/api/routes/", {"date": DAY.isoformat()}, format="json")

    assert created.status_code == 201
    body = created.json()
    assert len(body["stops"]) == 2
    assert (body["distance_m"], body["cost"]) == (None, None)
    assert "retry_distance" in body["allowed_actions"]
    assert body["start_blocker"]["code"] == "km_pending"

    maps.down = False
    retried = api.get(url()).json()
    assert retried["distance_m"] is not None
    assert retried["cost"] is not None
    assert "retry_distance" not in retried["allowed_actions"]


def test_una_ruta_por_fecha(db):
    Route.objects.create(date=DAY)

    with pytest.raises(IntegrityError), transaction.atomic():
        Route.objects.create(date=DAY)


def test_posición_diferible_permite_intercambiar(dispatch_settings, make_order):
    route = Route.objects.create(date=DAY)
    first = RouteStop.objects.create(route=route, order=make_order(), position=1)
    second = RouteStop.objects.create(route=route, order=make_order(), position=2)

    def check_now():
        # En la prueba nunca se confirma la transacción: se fuerza la verificación.
        with connection.cursor() as cursor:
            cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
            cursor.execute("SET CONSTRAINTS ALL DEFERRED")

    with transaction.atomic():
        first.position, second.position = 2, 1
        first.save()  # Por un momento hay dos paradas en la posición 2.
        second.save()
        check_now()

    with pytest.raises(IntegrityError), transaction.atomic():
        second.position = 2
        second.save()
        check_now()


def test_un_pedido_de_una_ruta_no_se_elimina(dispatch_settings, make_order):
    order = make_order()
    RouteStop.objects.create(route=Route.objects.create(date=date(2026, 12, 13)), order=order, position=1)

    with pytest.raises(ProtectedError):
        order.delete()


def test_straight_meters_es_razonable():
    from geo.points import straight_meters

    # 0,01° de latitud ≈ 1,1 km.
    assert 1100 <= straight_meters(Point.of("-38.73", "-72.6"), Point.of("-38.74", "-72.6")) <= 1115
