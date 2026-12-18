from datetime import date

import pytest
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from inventory.models import ImmutableMovementError, Shipment, ShipmentLine, StockAdjustment

pytestmark = pytest.mark.django_db


@pytest.fixture
def shipment():
    return Shipment.objects.create(arrival_date=date(2026, 12, 11))


def reject(**fields):
    with pytest.raises(IntegrityError), transaction.atomic():
        StockAdjustment.objects.create(**fields)


@pytest.mark.parametrize("quantity", [0, -5])
def test_la_base_rechaza_cantidades_no_positivas_en_un_cargamento(shipment, make_product, quantity):
    with pytest.raises(IntegrityError), transaction.atomic():
        ShipmentLine.objects.create(shipment=shipment, product=make_product(), quantity=quantity)


def test_la_base_rechaza_un_producto_repetido_en_el_cargamento(shipment, make_product):
    product = make_product()
    ShipmentLine.objects.create(shipment=shipment, product=product, quantity=10)
    with pytest.raises(IntegrityError), transaction.atomic():
        ShipmentLine.objects.create(shipment=shipment, product=product, quantity=5)


def test_la_base_rechaza_ajustes_inconsistentes(make_product):
    product = make_product()
    reject(product=product, counted=-1, expected=0, difference=-1)  # contado negativo
    reject(product=product, counted=10, expected=10, difference=0)  # sin diferencia
    reject(product=product, counted=10, expected=12, difference=3)  # diferencia ≠ contado − esperado


def test_un_ajuste_valido_se_guarda(make_product):
    adjustment = StockAdjustment.objects.create(product=make_product(), counted=117, expected=120, difference=-3)
    assert adjustment.voided_at is None


def test_los_movimientos_no_se_eliminan(shipment, make_product):
    product = make_product()
    line = ShipmentLine.objects.create(shipment=shipment, product=product, quantity=10)
    adjustment = StockAdjustment.objects.create(product=product, counted=5, expected=10, difference=-5)
    for movement in (shipment, line, adjustment):
        with pytest.raises(ImmutableMovementError):
            movement.delete()


def test_un_producto_con_movimientos_no_se_elimina(shipment, make_product):
    shipped, adjusted = make_product(), make_product()
    ShipmentLine.objects.create(shipment=shipment, product=shipped, quantity=10)
    StockAdjustment.objects.create(product=adjusted, counted=5, expected=0, difference=5)
    for product in (shipped, adjusted):
        with pytest.raises(ProtectedError):
            product.delete()
