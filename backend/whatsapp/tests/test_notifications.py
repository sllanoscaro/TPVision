"""Qué cambios de estado generan aviso y con qué datos (tarea 2.2)."""

from datetime import date, time

import pytest

from orders import services as order_services
from orders.models import OrderStatus as S
from orders.services import OrderConflict
from whatsapp import notifications
from whatsapp.models import DeliveryStatus, MessageKind, OutgoingMessage

pytestmark = pytest.mark.django_db


def templates(order) -> list[str]:
    return list(OutgoingMessage.objects.filter(order=order).order_by("id").values_list("template", flat=True))


def test_pedido_nuevo_no_avisa(make_order):
    order = make_order()
    assert templates(order) == []


def test_confirmar_avisa_con_fecha_y_franja(make_order):
    order = make_order(status=S.CONFIRMED)

    message = OutgoingMessage.objects.get(order=order)
    assert message.kind == MessageKind.ORDER_STATUS
    assert message.to_status == S.CONFIRMED
    assert message.status == DeliveryStatus.PENDING
    assert message.template == "pedido_confirmado"
    assert message.params == {
        "nombre": "María González",
        "bolsas": "20 bolsas",
        "fecha": "miércoles 23 de diciembre",
        "hora_inicio": "10:00",
        "hora_fin": "13:00",
    }


def test_en_reparto_desde_el_detalle_avisa_con_la_franja(make_order):
    order = make_order(status=S.OUT_FOR_DELIVERY)

    assert templates(order) == ["pedido_confirmado", "pedido_en_reparto"]
    reparto = OutgoingMessage.objects.get(order=order, template="pedido_en_reparto")
    assert reparto.params == {"nombre": "María González", "bolsas": "20 bolsas", "hora_inicio": "10:00", "hora_fin": "13:00"}


def test_entregar_avisa(make_order):
    order = make_order(status=S.OUT_FOR_DELIVERY)
    order_services.transition(order.pk, S.DELIVERED)

    assert templates(order)[-1] == "pedido_entregado"
    assert OutgoingMessage.objects.get(order=order, template="pedido_entregado").params == {
        "nombre": "María González",
        "bolsas": "20 bolsas",
    }


def test_entregar_un_pedido_pagado_avisa_solo_la_entrega(make_order):
    order = make_order(status=S.OUT_FOR_DELIVERY, paid=True)
    order_services.transition(order.pk, S.DELIVERED)

    order.refresh_from_db()
    assert order.status == S.FINALIZED
    assert templates(order) == ["pedido_confirmado", "pedido_en_reparto", "pedido_entregado"]


def test_marcar_el_pago_despues_de_entregar_no_avisa(make_order):
    order = make_order(status=S.OUT_FOR_DELIVERY)
    order_services.transition(order.pk, S.DELIVERED)
    order_services.set_paid(order.pk, True)

    order.refresh_from_db()
    assert order.status == S.FINALIZED
    assert templates(order) == ["pedido_confirmado", "pedido_en_reparto", "pedido_entregado"]


def test_reprogramar_y_reconfirmar_avisa_con_la_nueva_fecha(make_order):
    order = make_order(status=S.OUT_FOR_DELIVERY)
    order_services.transition(order.pk, S.RESCHEDULED)
    order_services.update_order(
        order.pk, {"delivery_date": date(2026, 12, 28), "window_from": time(15), "window_to": time(18)}
    )
    order_services.transition(order.pk, S.CONFIRMED)

    assert templates(order) == ["pedido_confirmado", "pedido_en_reparto", "pedido_reprogramado", "pedido_confirmado"]
    nuevo = OutgoingMessage.objects.filter(order=order, template="pedido_confirmado").last()
    assert (nuevo.params["fecha"], nuevo.params["hora_inicio"], nuevo.params["hora_fin"]) == (
        "lunes 28 de diciembre",
        "15:00",
        "18:00",
    )


def test_cancelar_un_pedido_confirmado_avisa(make_order):
    order = make_order(status=S.CONFIRMED)
    order_services.transition(order.pk, S.CANCELLED)

    assert templates(order) == ["pedido_confirmado", "pedido_cancelado"]
    assert OutgoingMessage.objects.get(order=order, template="pedido_cancelado").params == {
        "nombre": "María González",
        "bolsas": "20 bolsas",
        "fecha": "miércoles 23 de diciembre",
    }


def test_cancelar_un_pedido_pendiente_no_avisa(make_order):
    order = make_order()
    order_services.transition(order.pk, S.CANCELLED)

    assert templates(order) == []


def test_una_transicion_rechazada_no_deja_avisos(make_order, make_customer, make_product):
    customer = make_customer()
    order = order_services.create_order(
        customer=customer,
        lines=[{"product": make_product(stock=1), "quantity": 5}],
        delivery_date=date(2026, 12, 23),
        window_from=time(10),
        window_to=time(13),
        delivery_fee=0,
    )
    with pytest.raises(OrderConflict):
        order_services.transition(order.pk, S.CONFIRMED)  # stock insuficiente sin autorización

    assert templates(order) == []


def test_una_bolsa_va_en_singular(make_order):
    order = make_order(status=S.CONFIRMED, bags=1)
    assert OutgoingMessage.objects.get(order=order).params["bolsas"] == "1 bolsa"


def test_los_parametros_no_incluyen_montos(make_order):
    order = make_order(status=S.CONFIRMED)
    order_services.transition(order.pk, S.CANCELLED)

    for message in OutgoingMessage.objects.filter(order=order):
        assert set(message.params) <= {"nombre", "bolsas", "fecha", "hora_inicio", "hora_fin"}
        assert not any("$" in value for value in message.params.values())


@pytest.mark.parametrize(
    ("from_status", "to_status", "template"),
    [
        (None, S.PENDING, None),
        (S.PENDING, S.CONFIRMED, "pedido_confirmado"),
        (S.RESCHEDULED, S.CONFIRMED, "pedido_confirmado"),
        (S.CONFIRMED, S.OUT_FOR_DELIVERY, "pedido_en_reparto"),
        (S.OUT_FOR_DELIVERY, S.DELIVERED, "pedido_entregado"),
        (S.OUT_FOR_DELIVERY, S.RESCHEDULED, "pedido_reprogramado"),
        (S.CONFIRMED, S.CANCELLED, "pedido_cancelado"),
        (S.PENDING, S.CANCELLED, None),
        (S.DELIVERED, S.FINALIZED, None),
    ],
)
def test_tabla_de_avisos(from_status, to_status, template):
    assert notifications.template_for(from_status, to_status) == template
