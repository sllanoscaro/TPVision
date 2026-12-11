from datetime import date

import pytest
from django.utils import timezone

from inventory import stock
from inventory.models import Shipment, ShipmentLine, StockAdjustment
from orders import services as order_services
from orders.models import OrderStatus

from .conftest import S

pytestmark = pytest.mark.django_db


def receive(product, quantity, *, voided=False):
    shipment = Shipment.objects.create(arrival_date=date(2026, 12, 11), voided_at=timezone.now() if voided else None)
    ShipmentLine.objects.create(shipment=shipment, product=product, quantity=quantity)
    return shipment


def of(product) -> tuple[int, int, int]:
    return tuple(stock.levels([product.pk])[product.pk])


def test_los_conjuntos_de_estados_cubren_todos_los_estados():
    sets = (stock.OUT_STATUSES, stock.COMMITTED_STATUSES, stock.IGNORED_STATUSES)
    assert set().union(*sets) == set(OrderStatus.values)
    assert sum(len(s) for s in sets) == len(OrderStatus.values)  # sin solaparse


def test_producto_sin_movimientos_queda_en_cero(pellet):
    assert stock.levels() == {pellet.pk: stock.Levels(0, 0, 0)}


def test_cargamento_recibido(pellet):
    receive(pellet, 100)
    assert of(pellet) == (100, 0, 100)


def test_pedido_pendiente_no_cambia_el_stock(pellet, make_order):
    receive(pellet, 100)
    make_order([(pellet, 10)])
    assert of(pellet) == (100, 0, 100)


def test_ciclo_de_un_pedido(pellet, make_order):
    receive(pellet, 100)
    order = make_order([(pellet, 10)], S.CONFIRMED)
    assert of(pellet) == (100, 10, 90)  # pedido confirmado

    order_services.transition(order.pk, S.OUT_FOR_DELIVERY)
    assert of(pellet) == (90, 0, 90)  # salida a reparto

    order_services.transition(order.pk, S.RESCHEDULED)
    assert of(pellet) == (100, 10, 90)  # entrega no realizada

    order_services.transition(order.pk, S.CONFIRMED)
    order_services.transition(order.pk, S.OUT_FOR_DELIVERY)
    order_services.transition(order.pk, S.DELIVERED)
    assert of(pellet) == (90, 0, 90)
    order_services.set_paid(order.pk, True)  # pasa a Finalizado
    assert of(pellet) == (90, 0, 90)


def test_cancelacion_libera_lo_comprometido(pellet, make_order):
    receive(pellet, 100)
    order = make_order([(pellet, 10)], S.CONFIRMED)
    order_services.transition(order.pk, S.CANCELLED)
    assert of(pellet) == (100, 0, 100)


def test_bolsas_cambiadas_en_un_pedido_confirmado(pellet, make_order):
    receive(pellet, 100)
    order = make_order([(pellet, 10)], S.CONFIRMED)
    order_services.update_order(order.pk, {"lines": [{"product": pellet, "quantity": 12}]})
    assert of(pellet) == (100, 12, 88)


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (S.PENDING, (100, 0, 100)),
        (S.CONFIRMED, (100, 10, 90)),
        (S.OUT_FOR_DELIVERY, (90, 0, 90)),
        (S.DELIVERED, (90, 0, 90)),
        (S.FINALIZED, (90, 0, 90)),
        (S.RESCHEDULED, (100, 10, 90)),
        (S.CANCELLED, (100, 0, 100)),
    ],
)
def test_cada_estado(pellet, make_order, status, expected):
    receive(pellet, 100)
    make_order([(pellet, 10)], status)
    assert of(pellet) == expected


def test_lo_anulado_no_suma(pellet):
    receive(pellet, 200, voided=True)
    receive(pellet, 120)
    StockAdjustment.objects.create(product=pellet, counted=117, expected=120, difference=-3)
    StockAdjustment.objects.create(
        product=pellet, counted=100, expected=117, difference=-17, voided_at=timezone.now()
    )
    assert of(pellet) == (117, 0, 117)


def test_en_bodega_y_disponible_pueden_ser_negativos(pellet, andes, make_order):
    receive(pellet, 10)
    make_order([(pellet, 14)], S.CONFIRMED)
    make_order([(andes, 5)], S.DELIVERED)
    levels = stock.levels()
    assert levels[pellet.pk] == stock.Levels(10, 14, -4)
    assert levels[andes.pk] == stock.Levels(-5, 0, -5)


def test_varios_productos_se_calculan_por_separado(pellet, andes, make_order):
    receive(pellet, 80)
    receive(andes, 40)
    make_order([(pellet, 10), (andes, 4)], S.CONFIRMED)
    levels = stock.levels([pellet.pk, andes.pk])
    assert levels == {pellet.pk: stock.Levels(80, 10, 70), andes.pk: stock.Levels(40, 4, 36)}
