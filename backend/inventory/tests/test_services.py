from datetime import date, timedelta

import pytest
from django.utils import timezone

from inventory import services, stock
from inventory.models import Shipment, StockAdjustment
from inventory.services import InventoryConflict, InventoryValidationError
from orders import services as order_services

from .conftest import S

pytestmark = pytest.mark.django_db


def in_warehouse(product) -> int:
    return stock.levels([product.pk])[product.pk].in_warehouse


def ship(*lines, arrival_date=None):
    return services.register_shipment(
        arrival_date=arrival_date or timezone.localdate(),
        lines=[{"product": product, "quantity": quantity} for product, quantity in lines],
    )


def errors_of(call) -> dict:
    with pytest.raises(InventoryValidationError) as exc:
        call()
    return exc.value.errors


# --- Registro de cargamentos -------------------------------------------------


def test_cargamento_con_dos_productos(pellet, andes):
    shipment = ship((pellet, 80), (andes, 40))

    assert shipment.lines.count() == 2
    assert (in_warehouse(pellet), in_warehouse(andes)) == (80, 40)


def test_cargamento_sin_lineas():
    assert errors_of(lambda: services.register_shipment(arrival_date=timezone.localdate(), lines=[])) == {
        "lines": ["Agrega al menos un producto."]
    }


@pytest.mark.parametrize("quantity", [None, 0, -3, 1.5, "10", True])
def test_cantidad_invalida(pellet, quantity):
    errors = errors_of(lambda: ship((pellet, quantity)))
    assert errors == {"lines": {"0": {"quantity": [services.INVALID_QUANTITY]}}}


def test_producto_repetido(pellet):
    errors = errors_of(lambda: ship((pellet, 10), (pellet, 5)))
    assert errors == {
        "lines": {"1": {"product": ["Pellet Sur 15 kg ya está en el cargamento: suma las bolsas en una línea."]}}
    }


def test_fecha_futura(pellet):
    tomorrow = timezone.localdate() + timedelta(days=1)
    errors = errors_of(lambda: ship((pellet, 10), arrival_date=tomorrow))
    assert errors == {"arrival_date": ["La fecha de llegada no puede ser posterior a hoy."]}


def test_fecha_pasada_se_acepta(pellet):
    ship((pellet, 10), arrival_date=date(2026, 1, 2))
    assert in_warehouse(pellet) == 10


def test_producto_desactivado(make_product):
    off = make_product(brand="Viejo", is_active=False)
    errors = errors_of(lambda: ship((off, 10)))
    assert errors == {"lines": {"0": {"product": ["Viejo 15 kg está desactivado: elige otro producto."]}}}
    assert not Shipment.objects.exists()


# --- Anulación de cargamentos ------------------------------------------------


def test_corregir_un_cargamento_mal_ingresado(pellet):
    wrong = ship((pellet, 200))
    services.void_shipment(wrong.pk)
    ship((pellet, 120))

    wrong.refresh_from_db()
    assert wrong.voided_at is not None
    assert in_warehouse(pellet) == 120
    assert Shipment.objects.count() == 2


def test_cargamento_ya_anulado(pellet):
    shipment = ship((pellet, 10))
    services.void_shipment(shipment.pk)
    first = Shipment.objects.get(pk=shipment.pk).voided_at

    with pytest.raises(InventoryConflict) as exc:
        services.void_shipment(shipment.pk)
    assert (exc.value.code, exc.value.message) == ("already_voided", "Este cargamento ya está anulado.")
    assert Shipment.objects.get(pk=shipment.pk).voided_at == first  # definitiva


# --- Ajuste por conteo -------------------------------------------------------


def count(product, counted, expected=None, note=""):
    if expected is None:
        expected = in_warehouse(product)
    return services.register_count(product=product, counted=counted, expected=expected, note=note)


def test_merma(pellet):
    ship((pellet, 120))
    adjustment = count(pellet, 117, note="  3 bolsas mojadas ")

    assert (adjustment.expected, adjustment.difference, adjustment.note) == (120, -3, "3 bolsas mojadas")
    assert in_warehouse(pellet) == 117


def test_stock_inicial(pellet):
    adjustment = count(pellet, 250)
    assert (adjustment.expected, adjustment.difference) == (0, 250)
    assert in_warehouse(pellet) == 250


def test_conteo_igual_al_esperado(pellet):
    ship((pellet, 50))
    with pytest.raises(InventoryConflict) as exc:
        count(pellet, 50)
    assert exc.value.code == "count_matches"
    assert not StockAdjustment.objects.exists()


@pytest.mark.parametrize("counted", [None, -1, 2.5, "7", False])
def test_cantidad_contada_invalida(pellet, counted):
    errors = errors_of(lambda: count(pellet, counted, expected=0))
    assert errors == {"counted": [services.INVALID_COUNT]}


def test_producto_desactivado_se_ajusta(make_product):
    off = make_product(is_active=False)
    Shipment.objects.create(arrival_date=date(2026, 12, 1)).lines.create(product=off, quantity=6)

    count(off, 0)
    assert in_warehouse(off) == 0


def test_stock_que_cambio_mientras_se_contaba(pellet, make_order):
    ship((pellet, 120))
    order = make_order([(pellet, 10)], S.CONFIRMED)
    seen = in_warehouse(pellet)  # el administrador ve 120

    order_services.transition(order.pk, S.OUT_FOR_DELIVERY)  # entretanto sale un pedido
    with pytest.raises(InventoryConflict) as exc:
        count(pellet, 117, expected=seen)

    assert exc.value.code == "stock_changed"
    assert exc.value.extra == {"in_warehouse": 110}
    assert "ahora hay 110 bolsas en bodega" in exc.value.message
    assert not StockAdjustment.objects.exists()

    adjustment = count(pellet, 107, expected=110)  # repite con el valor nuevo
    assert adjustment.difference == -3
    assert in_warehouse(pellet) == 107


# --- Anulación de ajustes ----------------------------------------------------


def test_anular_un_ajuste(pellet):
    ship((pellet, 120))
    adjustment = count(pellet, 117)

    services.void_adjustment(adjustment.pk)

    adjustment.refresh_from_db()
    assert adjustment.voided_at is not None
    assert in_warehouse(pellet) == 120
    with pytest.raises(InventoryConflict) as exc:
        services.void_adjustment(adjustment.pk)
    assert exc.value.code == "already_voided"
