from datetime import date, time

import pytest

from orders import services as order_services
from orders.models import OrderStatus

DAY = date(2026, 12, 23)
MORNING = (time(10), time(13))


@pytest.fixture
def make_product(stocked_make_product):
    """Los avisos no tratan del stock: los productos parten con stock de sobra."""
    return stocked_make_product


@pytest.fixture
def make_order(make_customer, make_product):
    """Pedido Pendiente (o en `status`, avanzando por las transiciones normales)."""

    def _make(*, status=OrderStatus.PENDING, bags=20, name="María González", customer=None, paid=False):
        customer = customer or make_customer(name=name)
        order = order_services.create_order(
            customer=customer,
            lines=[{"product": make_product(), "quantity": bags}],
            delivery_date=DAY,
            window_from=MORNING[0],
            window_to=MORNING[1],
            delivery_fee=0,
        )
        path = {
            OrderStatus.PENDING: [],
            OrderStatus.CONFIRMED: [OrderStatus.CONFIRMED],
            OrderStatus.OUT_FOR_DELIVERY: [OrderStatus.CONFIRMED, OrderStatus.OUT_FOR_DELIVERY],
        }[status]
        for step in path:
            order_services.transition(order.pk, step)
        if paid:
            order_services.set_paid(order.pk, True)
        order.refresh_from_db()
        return order

    return _make
