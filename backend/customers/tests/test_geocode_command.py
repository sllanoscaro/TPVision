from datetime import date, time
from decimal import Decimal
from io import StringIO

import pytest
from django.core.management import CommandError, call_command

from orders import services
from orders.models import OrderStatus

pytestmark = pytest.mark.django_db


def run() -> str:
    out = StringIO()
    call_command("geocode_pending_customers", stdout=out)
    return out.getvalue()


@pytest.fixture
def pellet(make_product):
    return make_product()


def order_for(customer, pellet, *, status=OrderStatus.PENDING, **fields):
    order = services.create_order(
        customer=customer,
        lines=[{"product": pellet, "quantity": 5}],
        delivery_date=date(2026, 12, 17),
        window_from=time(10),
        window_to=time(13),
        **fields,
    )
    path = {
        OrderStatus.PENDING: [],
        OrderStatus.CONFIRMED: [OrderStatus.CONFIRMED],
        OrderStatus.OUT_FOR_DELIVERY: [OrderStatus.CONFIRMED, OrderStatus.OUT_FOR_DELIVERY],
        OrderStatus.CANCELLED: [OrderStatus.CANCELLED],
    }[status]
    for step in path:
        services.transition(order.pk, step)
    order.refresh_from_db()
    return order


def test_ubica_clientes_y_copia_a_sus_pedidos_abiertos(fake_maps, make_customer, pellet):
    fake_maps.locate("Av. Alemania 0671", "Temuco", "-38.7359121", "-72.6101234", "Av. Alemania 0671, Temuco")
    customer = make_customer(address="Av. Alemania 0671", commune="TEMUCO")
    pending = order_for(customer, pellet)
    confirmed = order_for(customer, pellet, status=OrderStatus.CONFIRMED)
    out_for_delivery = order_for(customer, pellet, status=OrderStatus.OUT_FOR_DELIVERY)
    cancelled = order_for(customer, pellet, status=OrderStatus.CANCELLED)
    elsewhere = order_for(customer, pellet, address="Los Aromos 45", commune="PLC", location_pending=True)

    output = run()

    customer.refresh_from_db()
    assert (customer.location_status, customer.latitude) == ("LOCATED", Decimal("-38.735912"))
    assert customer.formatted_address == "Av. Alemania 0671, Temuco"
    for order in (pending, confirmed):
        order.refresh_from_db()
        assert (order.location_status, order.longitude) == ("LOCATED", Decimal("-72.610123"))
    for order in (out_for_delivery, cancelled, elsewhere):
        order.refresh_from_db()
        assert order.location_status == "PENDING"
    assert "Clientes ubicados: 1. Con ubicación pendiente: 0. Pedidos actualizados: 2." in output


def test_descarta_resultados_de_otra_comuna(fake_maps, make_customer):
    fake_maps.addresses[("Los Robles 123", "Padre Las Casas")] = "OTHER_COMMUNE"
    customer = make_customer(address="Los Robles 123", commune="PLC")
    missing = make_customer(address="Calle Inexistente 999")

    output = run()

    for item in (customer, missing):
        item.refresh_from_db()
        assert item.location_status == "PENDING"
    assert "en otra comuna" in output
    assert "no encontrada" in output


def test_segunda_ejecución_no_consulta_a_los_ya_ubicados(fake_maps, make_customer):
    fake_maps.locate("Av. Alemania 0671", "Temuco", "-38.7", "-72.6")
    make_customer(address="Av. Alemania 0671", commune="TEMUCO")
    make_customer(address="Calle Inexistente 999")
    run()
    fake_maps.geocode_calls.clear()

    run()

    assert fake_maps.geocode_calls == [("Calle Inexistente 999", "Temuco")]


def test_google_caído_detiene_el_comando(fake_maps, make_customer):
    fake_maps.down = True
    customer = make_customer()

    with pytest.raises(CommandError, match="vuelve a ejecutar"):
        run()
    customer.refresh_from_db()
    assert customer.location_status == "PENDING"
