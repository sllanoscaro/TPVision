import datetime

import pytest

from dispatch.models import DispatchSettings, Route, RouteStatus
from geo import location

URL = "/api/settings/dispatch/"


@pytest.fixture
def maps(fake_maps):
    fake_maps.locate("Las Encinas 220", "Temuco", "-38.7301", "-72.6012", "Las Encinas 220, Temuco")
    fake_maps.locate("Los Robles 123", "Padre Las Casas", "-38.7669", "-72.5973", "Los Robles 123, PLC")
    return fake_maps


def preview(api, address="Las Encinas 220", commune="TEMUCO") -> str:
    return api.post("/api/geo/preview/", {"address": address, "commune": commune}, format="json").json()[
        "location_token"
    ]


def test_configuración_inicial_vacía(api):
    body = api.get(URL).json()

    assert body["origin_located"] is False
    assert body["origin_address"] == ""
    assert body["diesel_price"] is None


def test_guardar_el_origen_y_el_precio(api, maps):
    response = api.put(
        URL,
        {
            "origin_address": "Las Encinas 220",
            "origin_commune": "TEMUCO",
            "location_token": preview(api),
            "diesel_price": 1000,
        },
        format="json",
    )

    assert response.status_code == 200
    body = response.json()
    assert body["origin_located"] is True
    assert (body["origin_latitude"], body["origin_longitude"]) == ("-38.730100", "-72.601200")
    assert body["origin_formatted"] == "Las Encinas 220, Temuco"
    assert body["diesel_price"] == 1000
    assert "location_token" not in body


def test_el_origen_exige_un_token(api):
    response = api.put(URL, {"origin_address": "Las Encinas 220", "origin_commune": "TEMUCO"}, format="json")

    assert response.status_code == 400
    assert "location_token" in response.json()
    assert DispatchSettings.load().origin is None


@pytest.mark.parametrize("token", ["no-es-un-token", "otro"])
def test_token_inválido(api, token):
    response = api.put(
        URL, {"origin_address": "Las Encinas 220", "origin_commune": "TEMUCO", "location_token": token}, format="json"
    )

    assert response.status_code == 400
    assert response.json()["location_token"] == [location.INVALID]


def test_token_de_otra_dirección(api, maps):
    response = api.put(
        URL,
        {"origin_address": "Las Encinas 221", "origin_commune": "TEMUCO", "location_token": preview(api)},
        format="json",
    )

    assert response.status_code == 400
    assert response.json()["location_token"] == [location.CHANGED]


@pytest.mark.parametrize("price", [0, -100, "mil", None, 1000.5])
def test_precio_no_positivo_o_inválido(api, price):
    response = api.put(URL, {"diesel_price": price}, format="json")

    assert response.status_code == 400
    assert "diesel_price" in response.json()
    assert DispatchSettings.load().diesel_price is None


def test_cambiar_solo_el_precio_conserva_el_origen(api, maps):
    api.put(
        URL,
        {"origin_address": "Las Encinas 220", "origin_commune": "TEMUCO", "location_token": preview(api)},
        format="json",
    )

    response = api.put(URL, {"diesel_price": 1100}, format="json")

    assert response.status_code == 200
    assert (response.json()["diesel_price"], response.json()["origin_located"]) == (1100, True)


def test_cambio_de_origen_recalcula_las_rutas_en_borrador(api, maps):
    api.put(
        URL,
        {"origin_address": "Las Encinas 220", "origin_commune": "TEMUCO", "location_token": preview(api)},
        format="json",
    )
    draft = Route.objects.create(date=datetime.date(2026, 12, 12), distance_m=38400)
    finished = Route.objects.create(
        date=datetime.date(2026, 12, 11), distance_m=41200, status=RouteStatus.FINISHED
    )

    api.put(
        URL,
        {
            "origin_address": "Los Robles 123",
            "origin_commune": "PLC",
            "location_token": preview(api, "Los Robles 123", "PLC"),
        },
        format="json",
    )

    draft.refresh_from_db()
    finished.refresh_from_db()
    assert draft.distance_m is None
    assert finished.distance_m == 41200


@pytest.mark.parametrize("method", ["get", "put"])
def test_acceso(anon_api, forbidden_api, method):
    assert getattr(anon_api, method)(URL, {}, format="json").status_code == 401
    assert getattr(forbidden_api, method)(URL, {}, format="json").status_code == 403
