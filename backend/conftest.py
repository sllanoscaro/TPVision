"""Datos y clientes HTTP compartidos por las pruebas de las apps de negocio."""

from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

ADMIN_EMAIL = "admin@example.com"


@pytest.fixture
def admin_user(db, settings):
    settings.ALLOWED_EMAILS = frozenset({ADMIN_EMAIL})
    return get_user_model().objects.create(username="admin", email=ADMIN_EMAIL)


@pytest.fixture
def api(admin_user):
    """Cliente con sesión de una cuenta autorizada."""
    client = APIClient()
    client.force_login(admin_user)
    return client


@pytest.fixture
def anon_api(db, settings):
    """Cliente sin sesión."""
    settings.ALLOWED_EMAILS = frozenset({ADMIN_EMAIL})
    return APIClient()


@pytest.fixture
def forbidden_api(db, settings):
    """Cliente con sesión de una cuenta de Google que no está autorizada."""
    settings.ALLOWED_EMAILS = frozenset({ADMIN_EMAIL})
    user = get_user_model().objects.create(username="otra", email="otra@example.com")
    client = APIClient()
    client.force_login(user)
    return client


@pytest.fixture
def make_customer(db):
    from customers.models import Commune, Customer

    counter = iter(range(10_000_000, 99_999_999))

    def _make(**fields) -> Customer:
        values = {
            "name": "María José Pérez",
            "phone": f"+569{next(counter)}",
            "address": "Av. Alemania 0123",
            "commune": Commune.TEMUCO,
        }
        values.update(fields)
        return Customer.objects.create(**values)

    return _make


@pytest.fixture
def make_product(db):
    from products.models import Product

    counter = iter(range(1, 10_000))

    def _make(**fields) -> Product:
        values = {
            "brand": f"Marca {next(counter)}",
            "weight_kg": Decimal("15"),
            "unit_price": 4500,
        }
        values.update(fields)
        return Product.objects.create(**values)

    return _make



class FakeMaps:
    """Doble de `geo.google`: sin red, con respuestas configurables y llamadas contadas.

    - `addresses`: `{(dirección, comuna): (texto de Google, lat, lng)}` o un código
      de error ("NOT_FOUND", "OTHER_COMMUNE").
    - Las distancias se inventan desde las coordenadas (metros de Manhattan) salvo
      las fijadas en `meters`.
    - `down = True` hace que toda llamada lance `MapsUnavailable`.
    """

    def __init__(self):
        self.addresses: dict = {}
        self.meters: dict = {}
        self.down = False
        self.geocode_calls: list = []
        self.matrix_calls: list = []

    def geocode(self, address, commune_name):
        from geo import google
        from geo.points import Point

        self.geocode_calls.append((address, commune_name))
        if self.down:
            raise google.MapsUnavailable("caído")
        found = self.addresses.get((address, commune_name), "NOT_FOUND")
        if isinstance(found, str):
            raise google.GeocodeError(found)
        formatted, lat, lng = found
        return google.GeocodeResult(formatted_address=formatted, point=Point.of(lat, lng))

    def distance(self, a, b) -> int:
        if (a, b) in self.meters:
            return self.meters[(a, b)]
        return int((abs(a.lat - b.lat) + abs(a.lng - b.lng)) * 100_000)

    def route_matrix(self, origins, destinations):
        from geo import google

        self.matrix_calls.append((list(origins), list(destinations)))
        if self.down:
            raise google.MapsUnavailable("caído")
        return {(a, b): self.distance(a, b) for a in origins for b in destinations}

    def locate(self, address, commune_name, lat, lng, formatted=None):
        self.addresses[(address, commune_name)] = (formatted or f"{address}, {commune_name}", lat, lng)


@pytest.fixture
def fake_maps(settings):
    from unittest import mock

    settings.GOOGLE_MAPS_API_KEY = "clave-de-prueba"
    fake = FakeMaps()
    with (
        mock.patch("geo.google.geocode", fake.geocode),
        mock.patch("geo.google.route_matrix", fake.route_matrix),
    ):
        yield fake
