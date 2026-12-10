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

