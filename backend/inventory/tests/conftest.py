from datetime import date, time

import pytest

from orders import services as order_services
from orders.models import Order, OrderStatus

S = OrderStatus
DELIVERY = {"delivery_date": date(2026, 12, 17), "window_from": time(18), "window_to": time(21)}

# Camino de estados desde Pendiente hasta cada estado.
PATHS = {
    S.PENDING: (),
    S.CONFIRMED: (S.CONFIRMED,),
    S.OUT_FOR_DELIVERY: (S.CONFIRMED, S.OUT_FOR_DELIVERY),
    S.DELIVERED: (S.CONFIRMED, S.OUT_FOR_DELIVERY, S.DELIVERED),
    S.RESCHEDULED: (S.CONFIRMED, S.OUT_FOR_DELIVERY, S.RESCHEDULED),
    S.CANCELLED: (S.CANCELLED,),
}


@pytest.fixture
def pellet(make_product):
    return make_product(brand="Pellet Sur")


@pytest.fixture
def andes(make_product):
    from decimal import Decimal

    return make_product(brand="Pellet Andes", weight_kg=Decimal("18"))


@pytest.fixture
def make_order(make_customer):
    """Pedido con `lines` ([(producto, bolsas)]) llevado a `status` sin verificar el stock."""

    def _make(lines, status=S.PENDING, *, paid=False) -> Order:
        order = order_services.create_order(
            customer=make_customer(),
            lines=[{"product": product, "quantity": quantity} for product, quantity in lines],
            delivery_fee=0,
            **DELIVERY,
        )
        if status == S.FINALIZED:
            for step in PATHS[S.DELIVERED]:
                order_services.transition(order.pk, step, allow_shortage=True)
            order_services.set_paid(order.pk, True)
        else:
            for step in PATHS[status]:
                order_services.transition(order.pk, step, allow_shortage=True)
        order.refresh_from_db()
        return order

    return _make
