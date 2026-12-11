from decimal import Decimal
from unittest import mock

import pytest
from rest_framework import serializers

from geo import location
from geo.models import LocationStatus

URL = "/api/geo/preview/"
BODY = {"address": "Av. Alemania 0671", "commune": "TEMUCO"}


@pytest.fixture
def located(fake_maps):
    fake_maps.locate(
        "Av. Alemania 0671", "Temuco", "-38.7359121", "-72.6101234", "Av. Alemania 0671, Temuco, Araucanía"
    )
    return fake_maps


def test_dirección_encontrada(api, located):
    response = api.post(URL, BODY, format="json")

    assert response.status_code == 200
    body = response.json()
    assert body["formatted_address"] == "Av. Alemania 0671, Temuco, Araucanía"
    assert (body["latitude"], body["longitude"]) == ("-38.735912", "-72.610123")
    assert body["maps_url"] == "https://www.google.com/maps/search/?api=1&query=-38.735912%2C-72.610123"
    assert body["location_token"]
    assert located.geocode_calls == [("Av. Alemania 0671", "Temuco")]


def test_busca_con_el_nombre_de_la_comuna(api, fake_maps):
    api.post(URL, {"address": "Los Robles 123", "commune": "PLC"}, format="json")

    assert fake_maps.geocode_calls == [("Los Robles 123", "Padre Las Casas")]


def test_dirección_sin_resultados(api, fake_maps):
    response = api.post(URL, BODY, format="json")

    assert response.status_code == 422
    assert response.json()["code"] == "NOT_FOUND"
    assert "No pudimos ubicar esta dirección" in response.json()["detail"]


def test_resultado_en_otra_comuna(api, fake_maps):
    fake_maps.addresses[("Av. Alemania 0671", "Padre Las Casas")] = "OTHER_COMMUNE"

    response = api.post(URL, {**BODY, "commune": "PLC"}, format="json")

    assert response.status_code == 422
    assert response.json()["code"] == "OTHER_COMMUNE"
    assert "fuera de Padre Las Casas" in response.json()["detail"]
    assert "location_token" not in response.json()


def test_google_no_disponible(api, fake_maps):
    fake_maps.down = True

    response = api.post(URL, BODY, format="json")

    assert response.status_code == 503
    assert response.json()["code"] == "UNAVAILABLE"
    assert "ubicación pendiente" in response.json()["detail"]


def test_sin_key_responde_503(api, settings):
    settings.GOOGLE_MAPS_API_KEY = ""

    response = api.post(URL, BODY, format="json")

    assert response.status_code == 503


@pytest.mark.parametrize(
    "body, field",
    [({"commune": "TEMUCO"}, "address"), ({"address": "X 1", "commune": "SANTIAGO"}, "commune")],
)
def test_datos_inválidos(api, fake_maps, body, field):
    response = api.post(URL, body, format="json")

    assert response.status_code == 400
    assert field in response.json()
    assert fake_maps.geocode_calls == []


def test_sin_sesión(anon_api):
    assert anon_api.post(URL, BODY, format="json").status_code == 401


def test_cuenta_no_autorizada(forbidden_api):
    assert forbidden_api.post(URL, BODY, format="json").status_code == 403


# --- Token ---------------------------------------------------------------------


def token_for(api) -> str:
    return api.post(URL, BODY, format="json").json()["location_token"]


def test_token_válido(api, located):
    confirmed = location.read_token(token_for(api), address="Av. Alemania 0671 ", commune="TEMUCO")

    assert confirmed.latitude == Decimal("-38.735912")
    assert confirmed.formatted_address == "Av. Alemania 0671, Temuco, Araucanía"


def test_token_con_la_dirección_cambiada(api, located):
    token = token_for(api)

    with pytest.raises(location.InvalidLocationToken) as error:
        location.read_token(token, address="Av. Alemania 0672", commune="TEMUCO")
    assert error.value.message == location.CHANGED
    with pytest.raises(location.InvalidLocationToken):
        location.read_token(token, address="Av. Alemania 0671", commune="PLC")


def test_token_vencido(api, located):
    token = token_for(api)

    with mock.patch("django.core.signing.time.time", return_value=10**12):
        with pytest.raises(location.InvalidLocationToken) as error:
            location.read_token(token, address="Av. Alemania 0671", commune="TEMUCO")
    assert error.value.message == location.EXPIRED


def test_token_alterado(api, located):
    token = token_for(api)

    with pytest.raises(location.InvalidLocationToken) as error:
        location.read_token(token[:-2] + "xx", address="Av. Alemania 0671", commune="TEMUCO")
    assert error.value.message == location.INVALID


def test_location_fields(api, located):
    token = token_for(api)

    located_fields = location.location_fields(
        token=token, pending=False, address="Av. Alemania 0671", commune="TEMUCO"
    )
    assert located_fields["location_status"] == LocationStatus.LOCATED
    pending = location.location_fields(token=None, pending=True, address="x", commune="TEMUCO")
    assert pending == {
        "latitude": None,
        "longitude": None,
        "formatted_address": None,
        "location_status": LocationStatus.PENDING,
    }
    with pytest.raises(serializers.ValidationError) as error:
        location.location_fields(token=None, pending=False, address="x", commune="TEMUCO")
    assert error.value.detail == {"location_token": [location.REQUIRED]}
