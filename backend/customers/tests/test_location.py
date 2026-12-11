"""Ubicación de la dirección habitual (spec `customers`, delta de rutas-de-despacho)."""

from decimal import Decimal

import pytest

from customers.models import Customer
from geo import location

URL = "/api/customers/"
NEW = {"name": "Ana Muñoz", "phone": "9 8765 4321", "address": "Av. Alemania 0671", "commune": "TEMUCO"}


def detail(customer_id: int) -> str:
    return f"{URL}{customer_id}/"


@pytest.fixture
def maps(fake_maps):
    fake_maps.locate("Av. Alemania 0671", "Temuco", "-38.7359121", "-72.6101234", "Av. Alemania 0671, Temuco")
    fake_maps.locate("Los Robles 123", "Padre Las Casas", "-38.7669", "-72.5973", "Los Robles 123, PLC")
    return fake_maps


def preview(api, address="Av. Alemania 0671", commune="TEMUCO") -> str:
    response = api.post("/api/geo/preview/", {"address": address, "commune": commune}, format="json")
    assert response.status_code == 200
    return response.json()["location_token"]


def test_registro_con_dirección_ubicada(api, maps):
    response = api.post(URL, {**NEW, "location_token": preview(api)}, format="json")

    assert response.status_code == 201
    body = response.json()
    assert body["location_status"] == "LOCATED"
    assert (body["latitude"], body["longitude"]) == ("-38.735912", "-72.610123")
    assert body["formatted_address"] == "Av. Alemania 0671, Temuco"
    assert "location_token" not in body
    # Confirmar no vuelve a consultar a Google.
    assert len(maps.geocode_calls) == 1


def test_registro_con_ubicación_pendiente(api):
    response = api.post(URL, {**NEW, "location_pending": True}, format="json")

    assert response.status_code == 201
    assert response.json()["location_status"] == "PENDING"
    assert response.json()["latitude"] is None


def test_registro_sin_confirmar_la_ubicación(api):
    response = api.post(URL, NEW, format="json")

    assert response.status_code == 400
    assert response.json()["location_token"] == [location.REQUIRED]
    assert Customer.objects.count() == 0


def test_registro_con_la_dirección_cambiada_después_de_previsualizar(api, maps):
    token = preview(api)

    response = api.post(URL, {**NEW, "address": "Av. Alemania 0672", "location_token": token}, format="json")

    assert response.status_code == 400
    assert response.json()["location_token"] == [location.CHANGED]


def test_cambio_de_dirección_pide_confirmar(api, maps, make_customer):
    customer = make_customer(address="Av. Alemania 0671", commune="TEMUCO")

    rejected = api.patch(detail(customer.pk), {"address": "Los Robles 123", "commune": "PLC"}, format="json")
    assert rejected.status_code == 400
    assert rejected.json()["location_token"] == [location.REQUIRED]

    token = preview(api, "Los Robles 123", "PLC")
    response = api.patch(
        detail(customer.pk), {"address": "Los Robles 123", "commune": "PLC", "location_token": token}, format="json"
    )
    assert response.status_code == 200
    customer.refresh_from_db()
    assert (customer.address, customer.location_status) == ("Los Robles 123", "LOCATED")
    assert customer.latitude == Decimal("-38.766900")


def test_cambio_solo_de_comuna_pide_confirmar(api, make_customer):
    customer = make_customer(address="Los Robles 123", commune="TEMUCO")

    response = api.patch(detail(customer.pk), {"commune": "PLC"}, format="json")

    assert response.status_code == 400
    assert "location_token" in response.json()


def test_cambio_de_celular_conserva_la_ubicación(api, maps):
    created = api.post(URL, {**NEW, "location_token": preview(api)}, format="json").json()

    response = api.patch(detail(created["id"]), {"phone": "9 1111 2222"}, format="json")

    assert response.status_code == 200
    body = response.json()
    assert body["location_status"] == "LOCATED"
    assert body["latitude"] == "-38.735912"


def test_reenviar_la_misma_dirección_no_pide_ubicación(api, maps):
    created = api.post(URL, {**NEW, "location_token": preview(api)}, format="json").json()

    response = api.patch(
        detail(created["id"]), {"address": "Av. Alemania 0671 ", "commune": "TEMUCO", "name": "Ana M."}, format="json"
    )

    assert response.status_code == 200
    assert response.json()["location_status"] == "LOCATED"


def test_ubicar_un_cliente_pendiente_sin_cambiar_su_dirección(api, maps):
    created = api.post(URL, {**NEW, "location_pending": True}, format="json").json()

    response = api.patch(detail(created["id"]), {"location_token": preview(api)}, format="json")

    assert response.status_code == 200
    assert response.json()["location_status"] == "LOCATED"


def test_filtro_de_ubicación_pendiente(api, maps):
    api.post(URL, {**NEW, "location_token": preview(api)}, format="json")
    api.post(URL, {**NEW, "name": "Juan Soto", "phone": "9 2222 3333", "location_pending": True}, format="json")

    response = api.get(URL, {"location": "pending"})

    assert [item["name"] for item in response.json()] == ["Juan Soto"]
    assert len(api.get(URL).json()) == 2


def test_filtro_de_ubicación_desconocido(api):
    assert api.get(URL, {"location": "otra"}).status_code == 400
