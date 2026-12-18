import datetime

import pytest

from dispatch.models import Route, RouteStatus, Vehicle

URL = "/api/vehicles/"
KIA = {"name": "Kia Sorento 2013 (negro)", "capacity_kg": 450, "km_per_liter": "10"}


def detail(vehicle_id: int) -> str:
    return f"{URL}{vehicle_id}/"


def test_registro_de_un_vehículo(api):
    response = api.post(URL, KIA, format="json")

    assert response.status_code == 201
    body = response.json()
    assert (body["name"], body["capacity_kg"], body["km_per_liter"], body["is_active"]) == (
        "Kia Sorento 2013 (negro)",
        450,
        "10.00",
        True,
    )
    assert [item["name"] for item in api.get(URL).json()] == ["Kia Sorento 2013 (negro)"]


@pytest.mark.parametrize(
    "field, value, message",
    [
        ("capacity_kg", None, "capacidad"),
        ("capacity_kg", 0, "capacidad"),
        ("capacity_kg", -5, "capacidad"),
        ("capacity_kg", "450.5", "capacidad"),
        ("km_per_liter", None, "rendimiento"),
        ("km_per_liter", "", "rendimiento"),
        ("km_per_liter", "0", "rendimiento"),
        ("km_per_liter", "-1", "rendimiento"),
        ("name", "", "nombre"),
    ],
)
def test_datos_inválidos(api, field, value, message):
    response = api.post(URL, {**KIA, field: value}, format="json")

    assert response.status_code == 400
    assert message in response.json()[field][0]
    assert Vehicle.objects.count() == 0


@pytest.mark.parametrize("missing", ["name", "capacity_kg", "km_per_liter"])
def test_falta_un_dato(api, missing):
    response = api.post(URL, {k: v for k, v in KIA.items() if k != missing}, format="json")

    assert response.status_code == 400
    assert missing in response.json()


def test_restricciones_en_la_base_de_datos(db):
    from django.db import IntegrityError, transaction

    for values in ({"capacity_kg": 0, "km_per_liter": 10}, {"capacity_kg": 450, "km_per_liter": 0}):
        with pytest.raises(IntegrityError), transaction.atomic():
            Vehicle.objects.create(name="X", **values)


def test_edición(api):
    vehicle = api.post(URL, KIA, format="json").json()

    response = api.patch(detail(vehicle["id"]), {"km_per_liter": "9.5", "capacity_kg": 500}, format="json")

    assert response.status_code == 200
    assert (response.json()["km_per_liter"], response.json()["capacity_kg"]) == ("9.50", 500)


def test_eliminar_un_vehículo_sin_rutas(api):
    vehicle = api.post(URL, KIA, format="json").json()

    assert api.delete(detail(vehicle["id"])).status_code == 204
    assert Vehicle.objects.count() == 0


def test_eliminar_un_vehículo_usado_ofrece_desactivarlo(api):
    vehicle = Vehicle.objects.create(name="Kia", capacity_kg=450, km_per_liter=10)
    Route.objects.create(date=datetime.date(2026, 12, 11), vehicle=vehicle, status=RouteStatus.FINISHED)

    response = api.delete(detail(vehicle.pk))

    assert response.status_code == 409
    assert response.json() == {
        "detail": "Este vehículo se usó en rutas y no se puede eliminar. Puedes desactivarlo.",
        "code": "vehicle_used",
    }
    assert Vehicle.objects.filter(pk=vehicle.pk).exists()


def test_desactivar_y_reactivar(api):
    vehicle = Vehicle.objects.create(name="Kia", capacity_kg=450, km_per_liter=10)
    route = Route.objects.create(date=datetime.date(2026, 12, 11), vehicle=vehicle, status=RouteStatus.FINISHED)
    Vehicle.objects.create(name="Hyundai Mighty", capacity_kg=6750, km_per_liter=7)

    assert api.patch(detail(vehicle.pk), {"is_active": False}, format="json").status_code == 200

    assert [item["name"] for item in api.get(URL, {"active": "1"}).json()] == ["Hyundai Mighty"]
    assert len(api.get(URL).json()) == 2
    route.refresh_from_db()
    assert route.vehicle_id == vehicle.pk

    api.patch(detail(vehicle.pk), {"is_active": True}, format="json")
    assert len(api.get(URL, {"active": "1"}).json()) == 2


def test_lista_ordenada_por_capacidad(api):
    api.post(URL, {"name": "Hyundai Mighty 2022", "capacity_kg": 6750, "km_per_liter": "7"}, format="json")
    api.post(URL, KIA, format="json")

    assert [item["capacity_kg"] for item in api.get(URL).json()] == [450, 6750]


@pytest.mark.parametrize("method, path", [("get", URL), ("post", URL), ("patch", "1/"), ("delete", "1/")])
def test_acceso(anon_api, forbidden_api, method, path):
    url = path if path.startswith("/") else URL + path
    assert getattr(anon_api, method)(url, KIA, format="json").status_code == 401
    assert getattr(forbidden_api, method)(url, KIA, format="json").status_code == 403
