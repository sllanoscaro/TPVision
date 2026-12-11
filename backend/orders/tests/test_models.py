from datetime import time

import pytest
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from orders.models import DeliverySettings, ImmutableEventError, Order, OrderEvent, OrderLine

pytestmark = pytest.mark.django_db


@pytest.fixture
def order(make_customer):
    customer = make_customer()
    return Order.objects.create(
        customer=customer, address=customer.address, commune=customer.commune, delivery_fee=2000
    )


def test_la_migracion_crea_la_configuracion_con_cargo_cero():
    assert DeliverySettings.objects.get(pk=1).delivery_fee == 0
    assert DeliverySettings.load().pk == 1


def test_la_configuracion_es_una_sola_fila():
    with pytest.raises(IntegrityError), transaction.atomic():
        DeliverySettings.objects.create(pk=2, delivery_fee=100)


@pytest.mark.parametrize(("quantity", "price"), [(0, 4500), (-1, 4500), (1, 0), (1, -10)])
def test_la_base_rechaza_cantidades_y_precios_no_positivos(order, make_product, quantity, price):
    with pytest.raises(IntegrityError), transaction.atomic():
        OrderLine.objects.create(order=order, product=make_product(), quantity=quantity, unit_price=price)


def test_la_base_rechaza_un_producto_repetido_en_el_pedido(order, make_product):
    product = make_product()
    OrderLine.objects.create(order=order, product=product, quantity=1, unit_price=4500)
    with pytest.raises(IntegrityError), transaction.atomic():
        OrderLine.objects.create(order=order, product=product, quantity=2, unit_price=4500)


@pytest.mark.parametrize(("start", "end"), [(time(21), time(18)), (time(18), time(18)), (time(18), None)])
def test_la_base_rechaza_franjas_invalidas(order, start, end):
    order.window_from, order.window_to = start, end
    with pytest.raises(IntegrityError), transaction.atomic():
        order.save()


@pytest.mark.parametrize(("field", "value"), [("delivery_fee", -1), ("commune", "OSORNO"), ("status", "X")])
def test_la_base_rechaza_valores_invalidos(order, field, value):
    setattr(order, field, value)
    with pytest.raises(IntegrityError), transaction.atomic():
        order.save()


def test_no_se_puede_eliminar_un_cliente_con_pedidos(order):
    with pytest.raises(ProtectedError):
        order.customer.delete()


def test_no_se_puede_eliminar_un_producto_usado(order, make_product):
    product = make_product()
    OrderLine.objects.create(order=order, product=product, quantity=1, unit_price=4500)
    with pytest.raises(ProtectedError):
        product.delete()


def test_el_historial_no_se_modifica_ni_se_elimina(order):
    event = OrderEvent.objects.create(order=order, kind="STATUS_CHANGE", to_status="PENDING")

    event.to_status = "CONFIRMED"
    with pytest.raises(ImmutableEventError):
        event.save()
    with pytest.raises(ImmutableEventError):
        event.delete()


def test_totales_calculados(order, make_product):
    OrderLine.objects.create(order=order, product=make_product(), quantity=10, unit_price=4500)
    OrderLine.objects.create(order=order, product=make_product(), quantity=5, unit_price=5000)
    order.adjustment = -3000
    order.save()

    totals = Order.objects.with_totals().get(pk=order.pk)

    assert (totals.subtotal, totals.bags, totals.total) == (70000, 15, 69000)


def test_totales_de_un_pedido_sin_lineas(order):
    totals = Order.objects.with_totals().get(pk=order.pk)
    assert (totals.subtotal, totals.bags, totals.total) == (0, 0, 2000)


# --- Eliminación de clientes y productos usados desde la API --------------


def test_api_eliminar_un_cliente_con_pedidos_responde_409_y_ofrece_desactivar(api, order):
    response = api.delete(f"/api/customers/{order.customer.pk}/")

    assert response.status_code == 409
    assert response.json() == {
        "detail": "Este cliente tiene pedidos y no se puede eliminar. Puedes desactivarlo.",
        "code": "has_orders",
    }
    assert Order.objects.filter(pk=order.pk).exists()

    deactivated = api.patch(f"/api/customers/{order.customer.pk}/", {"is_active": False}, format="json")
    assert deactivated.status_code == 200
    assert api.get("/api/customers/").json() == []


def test_api_eliminar_un_producto_usado_responde_409_y_ofrece_desactivar(api, order, make_product):
    product = make_product()
    OrderLine.objects.create(order=order, product=product, quantity=1, unit_price=4500)

    response = api.delete(f"/api/products/{product.pk}/")

    assert response.status_code == 409
    assert response.json()["code"] == "used_in_orders"
    assert response.json()["detail"] == "Este producto tiene pedidos o movimientos de stock y no se puede eliminar. Puedes desactivarlo."
    product.refresh_from_db()
    assert api.patch(f"/api/products/{product.pk}/", {"is_active": False}, format="json").status_code == 200
    assert api.get("/api/products/", {"active": "1"}).json() == []
