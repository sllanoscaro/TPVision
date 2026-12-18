"""Dos confirmaciones simultáneas no reservan las mismas bolsas (tarea 4.4).

Usa transacciones reales (`transaction=True`, es decir, TransactionTestCase)
y dos hilos, cada uno con su conexión. El cálculo del stock se demora a
propósito: sin el bloqueo de los productos, las dos confirmaciones leerían
10 disponibles y las dos pasarían.
"""

import threading
import time as clock
from datetime import date, time

import pytest
from django.db import connection

from inventory import stock
from inventory.models import Shipment, ShipmentLine
from orders import services
from orders.models import Order, OrderStatus

S = OrderStatus


@pytest.mark.django_db(transaction=True)
def test_dos_confirmaciones_simultaneas(make_customer, make_product, monkeypatch):
    pellet = make_product(brand="Pellet Sur", stock=0)
    shipment = Shipment.objects.create(arrival_date=date(2026, 12, 11))
    ShipmentLine.objects.create(shipment=shipment, product=pellet, quantity=10)
    orders = [
        services.create_order(
            customer=make_customer(),
            lines=[{"product": pellet, "quantity": 8}],
            delivery_fee=0,
            delivery_date=date(2026, 12, 17),
            window_from=time(18),
            window_to=time(21),
        )
        for _ in range(2)
    ]

    real_levels = services.levels

    def slow_levels(*args, **kwargs):
        result = real_levels(*args, **kwargs)
        clock.sleep(0.3)
        return result

    monkeypatch.setattr(services, "levels", slow_levels)
    barrier = threading.Barrier(2)
    outcomes: dict[int, str] = {}

    def confirm(order_id: int) -> None:
        try:
            barrier.wait()
            services.transition(order_id, S.CONFIRMED)
            outcomes[order_id] = "confirmed"
        except services.OrderConflict as exc:
            outcomes[order_id] = exc.code
        finally:
            connection.close()

    threads = [threading.Thread(target=confirm, args=(order.pk,)) for order in orders]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)

    assert sorted(outcomes.values()) == ["confirmed", "insufficient_stock"]
    assert Order.objects.filter(status=S.CONFIRMED).count() == 1
    assert stock.levels([pellet.pk])[pellet.pk] == stock.Levels(10, 8, 2)

    # Salvo que el administrador confirme igual.
    rejected = next(pk for pk, outcome in outcomes.items() if outcome == "insufficient_stock")
    services.transition(rejected, S.CONFIRMED, allow_shortage=True)
    assert stock.levels([pellet.pk])[pellet.pk] == stock.Levels(10, 16, -6)
