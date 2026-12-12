from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import pytest

from forecast.models import SalesHistoryPeriod
from orders import services as order_services
from orders.models import Order, OrderStatus

S = OrderStatus
CHILE = ZoneInfo("America/Santiago")
TODAY = date(2026, 12, 12)

# Camino de estados desde Pendiente hasta cada estado.
PATHS = {
    S.PENDING: (),
    S.CONFIRMED: (S.CONFIRMED,),
    S.OUT_FOR_DELIVERY: (S.CONFIRMED, S.OUT_FOR_DELIVERY),
    S.DELIVERED: (S.CONFIRMED, S.OUT_FOR_DELIVERY, S.DELIVERED),
    S.RESCHEDULED: (S.CONFIRMED, S.OUT_FOR_DELIVERY, S.RESCHEDULED),
    S.CANCELLED: (S.CANCELLED,),
}


def chile(day: date, hour: int = 12, minute: int = 0) -> datetime:
    return datetime.combine(day, time(hour, minute), tzinfo=CHILE)


def history(*periods: tuple[date, date, int]) -> None:
    """Reemplaza el historial por `periods` ([(desde, hasta, bolsas)])."""
    SalesHistoryPeriod.objects.all().delete()
    for start, end, bags in periods:
        SalesHistoryPeriod.objects.create(start_date=start, end_date=end, bags=bags)


@pytest.fixture
def pellet(make_product):
    return make_product(brand="Pellet Sur")


@pytest.fixture
def make_order(make_customer, pellet):
    """Pedido de `bags` bolsas llevado a `status` sin verificar el stock. Con
    `delivered_at`, fija el momento real de la entrega."""

    def _make(bags: int, status=S.PENDING, *, delivery_date=TODAY, delivered_at=None, product=None) -> Order:
        order = order_services.create_order(
            customer=make_customer(),
            lines=[{"product": product or pellet, "quantity": bags}],
            delivery_fee=0,
            delivery_date=delivery_date,
            window_from=time(18),
            window_to=time(21),
        )
        steps = PATHS[S.DELIVERED] if status == S.FINALIZED else PATHS[status]
        for step in steps:
            order_services.transition(order.pk, step, allow_shortage=True)
        if status == S.FINALIZED:
            order_services.set_paid(order.pk, True)
        if delivered_at is not None:
            Order.objects.filter(pk=order.pk).update(delivered_at=delivered_at)
        order.refresh_from_db()
        assert order.status == status
        return order

    return _make
