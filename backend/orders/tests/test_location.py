"""Ubicación de la dirección de entrega (spec `orders`, delta de rutas-de-despacho)."""

from decimal import Decimal

import pytest

from customers.models import Customer
from geo import location
from orders import services
from orders.models import Order, OrderStatus

URL = "/api/orders/"


def detail(order_id: int) -> str:
    return f"{URL}{order_id}/"


@pytest.fixture
def maps(fake_maps):
    fake_maps.locate("Av. Alemania 0671", "Temuco", "-38.7359121", "-72.6101234", "Av. Alemania 0671, Temuco")
    fake_maps.locate("Los Aromos 45", "Padre Las Casas", "-38.7669", "-72.5973", "Los Aromos 45, PLC")
    return fake_maps


@pytest.fixture
def located_customer(make_customer):
    return make_customer(
        address="Av. Alemania 0671",
        commune="TEMUCO",
        latitude=Decimal("-38.735912"),
        longitude=Decimal("-72.610123"),
        formatted_address="Av. Alemania 0671, Temuco",
        location_status="LOCATED",
    )


@pytest.fixture
def pellet(make_product):
    return make_product()


@pytest.fixture
def create(api, pellet):
    def _create(customer, **fields):
        body = {"customer": customer.pk, "lines": [{"product": pellet.pk, "quantity": 10}], **fields}
        response = api.post(URL, body, format="json")
        assert response.status_code == 201, response.json()
        return response.json()

    return _create


def preview(api, address="Los Aromos 45", commune="PLC") -> str:
    response = api.post("/api/geo/preview/", {"address": address, "commune": commune}, format="json")
    return response.json()["location_token"]


def test_pedido_de_un_cliente_ubicado_copia_la_ubicación_sin_consultar_a_google(create, located_customer, maps):
    order = create(located_customer)

    assert (order["address"], order["commune"]) == ("Av. Alemania 0671", "TEMUCO")
    assert order["location_status"] == "LOCATED"
    assert (order["latitude"], order["longitude"]) == ("-38.735912", "-72.610123")
    assert order["formatted_address"] == "Av. Alemania 0671, Temuco"
    assert maps.geocode_calls == []
    assert maps.matrix_calls == []


def test_pedido_de_un_cliente_con_ubicación_pendiente(create, make_customer):
    order = create(make_customer())

    assert order["location_status"] == "PENDING"
    assert order["latitude"] is None


def test_crear_con_otra_dirección_exige_ubicarla(api, pellet, located_customer, maps):
    body = {
        "customer": located_customer.pk,
        "lines": [{"product": pellet.pk, "quantity": 10}],
        "address": "Los Aromos 45",
        "commune": "PLC",
    }

    rejected = api.post(URL, body, format="json")
    assert rejected.status_code == 400
    assert rejected.json()["location_token"] == [location.REQUIRED]

    created = api.post(URL, {**body, "location_token": preview(api)}, format="json")
    assert created.status_code == 201
    assert created.json()["latitude"] == "-38.766900"


def test_entrega_en_otra_dirección(api, create, located_customer, maps):
    order = create(located_customer)

    response = api.patch(
        detail(order["id"]),
        {"address": "Los Aromos 45", "commune": "PLC", "location_token": preview(api)},
        format="json",
    )

    assert response.status_code == 200
    body = response.json()
    assert (body["address"], body["location_status"], body["latitude"]) == ("Los Aromos 45", "LOCATED", "-38.766900")
    located_customer.refresh_from_db()
    assert located_customer.address == "Av. Alemania 0671"
    assert located_customer.latitude == Decimal("-38.735912")


def test_cambiar_la_dirección_sin_ubicarla(api, create, located_customer):
    order = create(located_customer)

    response = api.patch(detail(order["id"]), {"address": "Los Aromos 45"}, format="json")

    assert response.status_code == 400
    assert response.json()["location_token"] == [location.REQUIRED]
    assert Order.objects.get(pk=order["id"]).address == "Av. Alemania 0671"


def test_cambiar_la_dirección_con_ubicación_pendiente(api, create, located_customer):
    order = create(located_customer)

    response = api.patch(
        detail(order["id"]), {"address": "Los Aromos 45", "commune": "PLC", "location_pending": True}, format="json"
    )

    assert response.status_code == 200
    assert (response.json()["location_status"], response.json()["latitude"]) == ("PENDING", None)


def test_token_de_otra_dirección(api, create, located_customer, maps):
    order = create(located_customer)

    response = api.patch(
        detail(order["id"]),
        {"address": "Los Aromos 46", "commune": "PLC", "location_token": preview(api)},
        format="json",
    )

    assert response.status_code == 400
    assert response.json()["location_token"] == [location.CHANGED]


def test_pin_mal_ubicado_actualiza_también_al_cliente(api, create, located_customer, maps):
    previous = create(located_customer)
    order = create(located_customer)

    response = api.patch(
        detail(order["id"]),
        {
            "address": "Los Aromos 45",
            "commune": "PLC",
            "location_token": preview(api),
            "update_customer_address": True,
        },
        format="json",
    )

    assert response.status_code == 200
    customer = Customer.objects.get(pk=located_customer.pk)
    assert (customer.address, customer.commune, customer.location_status) == ("Los Aromos 45", "PLC", "LOCATED")
    assert customer.latitude == Decimal("-38.766900")
    assert customer.formatted_address == "Los Aromos 45, PLC"
    # Los demás pedidos conservan su dirección; los siguientes copian la nueva.
    assert api.get(detail(previous["id"])).json()["address"] == "Av. Alemania 0671"
    following = create(located_customer)
    assert (following["address"], following["latitude"]) == ("Los Aromos 45", "-38.766900")


def test_entrega_puntual_con_la_opción_desmarcada(api, create, located_customer, maps):
    order = create(located_customer)

    api.patch(
        detail(order["id"]),
        {"address": "Los Aromos 45", "commune": "PLC", "location_token": preview(api), "update_customer_address": False},
        format="json",
    )

    located_customer.refresh_from_db()
    assert located_customer.address == "Av. Alemania 0671"


def test_corregir_la_ubicación_sin_cambiar_el_texto(api, create, make_customer, maps):
    order = create(make_customer(address="Av. Alemania 0671", commune="TEMUCO"))
    assert order["location_status"] == "PENDING"

    response = api.patch(
        detail(order["id"]), {"location_token": preview(api, "Av. Alemania 0671", "TEMUCO")}, format="json"
    )

    assert response.status_code == 200
    assert response.json()["location_status"] == "LOCATED"


def test_reprogramado_no_admite_cambiar_la_ubicación(api, create, located_customer, maps):
    order = create(located_customer, delivery_date="2026-12-17", window_from="10:00", window_to="13:00")
    for status in (OrderStatus.CONFIRMED, OrderStatus.OUT_FOR_DELIVERY, OrderStatus.RESCHEDULED):
        services.transition(order["id"], status)

    response = api.patch(
        detail(order["id"]), {"location_token": preview(api, "Av. Alemania 0671", "TEMUCO")}, format="json"
    )

    assert response.status_code == 409
    assert response.json()["code"] == "delivery_only"
