from datetime import date, time
from decimal import Decimal

import pytest

from dispatch.models import DispatchSettings, Vehicle
from geo.points import Point
from orders import services as order_services
from orders.models import OrderStatus

DAY = date(2026, 12, 12)
MORNING = (time(10), time(13))
EVENING = (time(18), time(21))
ORIGIN = Point.of("-38.730000", "-72.600000")


@pytest.fixture
def make_product(stocked_make_product):
    """Las rutas no tratan del stock: los productos parten con stock de sobra."""
    return stocked_make_product


@pytest.fixture
def maps(fake_maps):
    return fake_maps


@pytest.fixture
def dispatch_settings(db):
    settings = DispatchSettings.load()
    settings.origin_address = "Las Encinas 220"
    settings.origin_commune = "TEMUCO"
    settings.origin_lat, settings.origin_lng = ORIGIN
    settings.origin_formatted = "Las Encinas 220, Temuco"
    settings.diesel_price = 1000
    settings.save()
    return settings


@pytest.fixture
def kia(db):
    return Vehicle.objects.create(name="Kia Sorento 2013", capacity_kg=450, km_per_liter=Decimal("10"))


@pytest.fixture
def mighty(db):
    return Vehicle.objects.create(name="Hyundai Mighty 2022", capacity_kg=6750, km_per_liter=Decimal("7"))


@pytest.fixture
def sack15(make_product):
    return make_product(brand="Pellet Sur", weight_kg=Decimal("15"))


@pytest.fixture
def sack18(make_product):
    return make_product(brand="Pellet Norte", weight_kg=Decimal("18"))


@pytest.fixture
def make_order(make_customer, sack15):
    """Pedido Confirmado y ubicado en `point` ("lat,lng" o `None` para ubicación pendiente)."""

    def _make(
        point: str | None = "-38.740000,-72.600000",
        *,
        window=MORNING,
        day=DAY,
        bags=10,
        product=None,
        status=OrderStatus.CONFIRMED,
        name="Cliente",
        delivery_fee=2000,
        lines=None,
    ):
        location = {}
        if point is not None:
            lat, lng = point.split(",")
            location = {
                "latitude": Decimal(lat),
                "longitude": Decimal(lng),
                "formatted_address": f"{name}, Temuco",
                "location_status": "LOCATED",
            }
        customer = make_customer(name=name, **location)
        order = order_services.create_order(
            customer=customer,
            lines=lines or [{"product": product or sack15, "quantity": bags}],
            delivery_date=day,
            window_from=window[0],
            window_to=window[1],
            delivery_fee=delivery_fee,
        )
        if status != OrderStatus.PENDING:
            order_services.transition(order.pk, OrderStatus.CONFIRMED)
        order.refresh_from_db()
        return order

    return _make


def url(day: date = DAY, suffix: str = "") -> str:
    return f"/api/routes/{day.isoformat()}/{suffix}"


def order_ids(body) -> list[int]:
    return [stop["order_id"] for stop in body["stops"]]
