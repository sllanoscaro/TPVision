from datetime import date, time
from itertools import product as pairs

import pytest

from orders import services
from orders.models import DeliverySettings, Order, OrderEventKind, OrderStatus
from orders.services import OrderConflict, OrderValidationError, TRANSITIONS

S = OrderStatus
pytestmark = pytest.mark.django_db

DELIVERY = {"delivery_date": date(2026, 12, 17), "window_from": time(18), "window_to": time(21)}


@pytest.fixture
def customer(make_customer):
    return make_customer(address="Av. Alemania 0123", commune="TEMUCO")


@pytest.fixture
def pellet(make_product):
    return make_product(brand="Pellet Sur", unit_price=4500)


@pytest.fixture
def new_order(customer, pellet):
    def _new(**fields) -> Order:
        values = {"customer": customer, "lines": [{"product": pellet, "quantity": 10}], "delivery_fee": 2000}
        values.update(fields)
        return services.create_order(**values)

    return _new


def totals(order: Order) -> tuple[int, int, int]:
    order = Order.objects.with_totals().get(pk=order.pk)
    return order.subtotal, order.bags, order.total


def history(order: Order) -> list[tuple[str | None, str | None]]:
    return [(e.from_status, e.to_status) for e in order.events.filter(kind=OrderEventKind.STATUS_CHANGE)]


def advance(order: Order, *statuses: str) -> Order:
    for status in statuses:
        order = services.transition(order.pk, status)
    return order


def confirmed(new_order) -> Order:
    return advance(new_order(**DELIVERY), S.CONFIRMED)


def out_for_delivery(new_order) -> Order:
    return advance(new_order(**DELIVERY), S.CONFIRMED, S.OUT_FOR_DELIVERY)


# --- 4.2 Creación ----------------------------------------------------------


def test_pedido_nuevo_queda_pendiente_y_copia_datos_del_cliente(new_order, customer):
    order = new_order()

    assert order.status == S.PENDING
    assert order.created_at is not None
    assert (order.address, order.commune) == (customer.address, customer.commune)
    assert order.lines.get().unit_price == 4500
    assert history(order) == [(None, S.PENDING)]


def test_toma_el_cargo_configurado(new_order):
    settings = DeliverySettings.load()
    settings.delivery_fee = 2500
    settings.save()

    order = new_order(delivery_fee=None)
    assert order.delivery_fee == 2500

    settings.delivery_fee = 3000
    settings.save()
    order.refresh_from_db()
    assert order.delivery_fee == 2500  # los pedidos existentes conservan su cargo


def test_cargo_distinto_en_un_pedido(new_order):
    settings = DeliverySettings.load()
    settings.delivery_fee = 2000
    settings.save()

    assert new_order(delivery_fee=0).delivery_fee == 0
    assert DeliverySettings.load().delivery_fee == 2000


def test_entrega_en_otra_direccion_no_cambia_al_cliente(new_order, customer):
    order = new_order(address="Los Aromos 45 (casa de la hija)", commune="PLC", location_pending=True)

    customer.refresh_from_db()
    assert (order.address, order.commune) == ("Los Aromos 45 (casa de la hija)", "PLC")
    assert (customer.address, customer.commune) == ("Av. Alemania 0123", "TEMUCO")


def test_total_con_descuento(new_order):
    order = new_order(adjustment=-3000)
    assert totals(order) == (45000, 10, 44000)


def test_pedido_con_dos_productos(new_order, pellet, make_product):
    other = make_product(unit_price=5000)
    order = new_order(lines=[{"product": pellet, "quantity": 10}, {"product": other, "quantity": 5}])

    assert totals(order)[1] == 15
    assert sorted(order.lines.values_list("unit_price", flat=True)) == [4500, 5000]


@pytest.mark.parametrize(
    ("fields", "field", "message"),
    [
        ({"customer": None}, "customer", "Elige un cliente."),
        ({"lines": []}, "lines", "Agrega al menos un producto."),
        ({"adjustment": -50000}, "adjustment", "El total no puede ser negativo"),
        ({"window_from": time(21), "window_to": time(18)}, "window_to", "franja no es válida"),
        ({"window_from": time(18)}, "window_to", "inicio y la de término"),
    ],
)
def test_validaciones_al_crear(new_order, fields, field, message):
    with pytest.raises(OrderValidationError) as error:
        new_order(**fields)

    assert message in error.value.errors[field][0]
    assert not Order.objects.exists()


def test_cliente_desactivado(new_order, customer):
    customer.is_active = False
    customer.save()

    with pytest.raises(OrderValidationError) as error:
        new_order()
    assert "desactivado" in error.value.errors["customer"][0]


def test_producto_desactivado(new_order, pellet):
    pellet.is_active = False
    pellet.save()

    with pytest.raises(OrderValidationError) as error:
        new_order()
    assert "desactivado" in error.value.errors["lines"][0]


def test_producto_repetido(new_order, pellet):
    with pytest.raises(OrderValidationError) as error:
        new_order(lines=[{"product": pellet, "quantity": 1}, {"product": pellet, "quantity": 2}])
    assert "modifica la cantidad de esa línea" in error.value.errors["lines"][0]


@pytest.mark.parametrize("quantity", [0, -1])
def test_cantidad_invalida(new_order, pellet, quantity):
    with pytest.raises(OrderValidationError) as error:
        new_order(lines=[{"product": pellet, "quantity": quantity}])
    assert "cantidad" in error.value.errors["lines"][0]


# --- 4.3 Transiciones ------------------------------------------------------


def reach(new_order, status: str) -> Order:
    """Un pedido en el estado pedido, llegando por transiciones válidas."""
    paths = {
        S.PENDING: (),
        S.CONFIRMED: (S.CONFIRMED,),
        S.OUT_FOR_DELIVERY: (S.CONFIRMED, S.OUT_FOR_DELIVERY),
        S.RESCHEDULED: (S.CONFIRMED, S.OUT_FOR_DELIVERY, S.RESCHEDULED),
        S.DELIVERED: (S.CONFIRMED, S.OUT_FOR_DELIVERY, S.DELIVERED),
        S.CANCELLED: (S.CANCELLED,),
    }
    if status == S.FINALIZED:
        order = reach(new_order, S.DELIVERED)
        return services.set_paid(order.pk, True)
    return advance(new_order(**DELIVERY), *paths[status])


VALID = [(start, end) for start, targets in TRANSITIONS.items() for end in targets]
INVALID = [(start, end) for start, end in pairs(S.values, S.values) if (start, end) not in VALID]


@pytest.mark.parametrize(("start", "end"), VALID)
def test_transiciones_permitidas(new_order, start, end):
    order = reach(new_order, start)

    order = services.transition(order.pk, end)

    assert order.status == end
    assert history(order)[-1] == (start, end)


@pytest.mark.parametrize(("start", "end"), INVALID)
def test_transiciones_no_permitidas(new_order, start, end):
    order = reach(new_order, start)
    events = order.events.count()

    with pytest.raises(OrderConflict) as error:
        services.transition(order.pk, end)

    assert error.value.code == "transition_not_allowed"
    order.refresh_from_db()
    assert order.status == start
    assert order.events.count() == events


def test_pendiente_a_entregado_explica_que_no_esta_permitido(new_order):
    with pytest.raises(OrderConflict) as error:
        services.transition(new_order().pk, S.DELIVERED)
    assert str(error.value) == (
        "La transición no está permitida: no se puede pasar de Pendiente a Entregado."
    )


@pytest.mark.parametrize(
    ("start", "label"), [(S.FINALIZED, "Finalizado"), (S.CANCELLED, "Cancelado")]
)
def test_estado_final_explica_que_no_esta_permitido(new_order, start, label):
    order = reach(new_order, start)
    with pytest.raises(OrderConflict) as error:
        services.transition(order.pk, S.CONFIRMED)
    assert error.value.code == "transition_not_allowed"
    assert str(error.value) == (
        f"La transición no está permitida: el pedido está {label} y ya no cambia de estado."
    )


@pytest.mark.parametrize("missing", ["delivery_date", "window_from"])
def test_confirmar_sin_entrega_acordada(new_order, missing):
    delivery = {**DELIVERY, missing: None}
    if missing == "window_from":
        delivery["window_to"] = None
    order = new_order(**delivery)

    with pytest.raises(OrderConflict) as error:
        services.transition(order.pk, S.CONFIRMED)

    assert error.value.code == "delivery_required"
    assert "Falta acordar la entrega" in error.value.message


def test_entregado_guarda_la_fecha_real(new_order):
    order = advance(out_for_delivery(new_order), S.DELIVERED)
    assert order.status == S.DELIVERED
    assert order.delivered_at is not None


def test_entrega_fallida_y_vuelta_a_confirmado_con_nueva_fecha(new_order):
    order = advance(out_for_delivery(new_order), S.RESCHEDULED)

    services.update_order(order.pk, {"delivery_date": date(2026, 12, 19), "window_from": time(10), "window_to": time(12)})
    order = services.transition(order.pk, S.CONFIRMED)

    assert (order.status, order.delivery_date, order.window_from) == (S.CONFIRMED, date(2026, 12, 19), time(10))


def test_no_se_cancela_un_pedido_pagado(new_order):
    order = confirmed(new_order)
    services.set_paid(order.pk, True)

    with pytest.raises(OrderConflict) as error:
        services.transition(order.pk, S.CANCELLED)

    assert error.value.code == "paid"
    assert "primero desmarca el pago" in error.value.message
    services.set_paid(order.pk, False)
    assert services.transition(order.pk, S.CANCELLED).status == S.CANCELLED


def test_pagado_antes_de_entregar_finaliza_al_entregar(new_order):
    order = out_for_delivery(new_order)
    services.set_paid(order.pk, True)

    order = services.transition(order.pk, S.DELIVERED)

    assert order.status == S.FINALIZED
    assert history(order)[-2:] == [(S.OUT_FOR_DELIVERY, S.DELIVERED), (S.DELIVERED, S.FINALIZED)]


def test_pagado_despues_de_entregar_finaliza_al_pagar(new_order):
    order = advance(out_for_delivery(new_order), S.DELIVERED)

    order = services.set_paid(order.pk, True)

    assert order.status == S.FINALIZED
    assert history(order)[-1] == (S.DELIVERED, S.FINALIZED)


def test_historial_completo_en_orden(new_order):
    order = out_for_delivery(new_order)
    assert history(order) == [
        (None, S.PENDING),
        (S.PENDING, S.CONFIRMED),
        (S.CONFIRMED, S.OUT_FOR_DELIVERY),
    ]


# --- 4.4 Pago --------------------------------------------------------------


def test_pago_antes_del_despacho_no_cambia_el_estado(new_order):
    order = services.set_paid(confirmed(new_order).pk, True)
    assert (order.status, order.is_paid) == (S.CONFIRMED, True)


@pytest.mark.parametrize("status", [S.CANCELLED, S.FINALIZED])
def test_pago_bloqueado_en_cancelado_y_finalizado(new_order, status):
    order = reach(new_order, status)

    with pytest.raises(OrderConflict) as error:
        services.set_paid(order.pk, not order.is_paid)

    assert error.value.code == "payment_locked"


# --- 4.4 Edición según el estado ------------------------------------------


@pytest.mark.parametrize("status", [S.PENDING, S.CONFIRMED])
def test_en_pendiente_y_confirmado_se_edita_todo(new_order, pellet, make_product, status):
    order = reach(new_order, status)
    other = make_product(unit_price=5000)

    services.update_order(
        order.pk,
        {
            "lines": [{"product": pellet, "quantity": 4}, {"product": other, "quantity": 2}],
            "address": "Los Aromos 45",
            "commune": "PLC",
            "delivery_date": date(2026, 12, 18),
            "window_from": time(9),
            "window_to": time(11),
            "delivery_fee": 0,
            "adjustment": 500,
        },
        location_pending=True,
    )

    order.refresh_from_db()
    assert (order.address, order.commune, order.delivery_fee, order.adjustment) == ("Los Aromos 45", "PLC", 0, 500)
    assert totals(order) == (28000, 6, 28500)


def test_recalculo_al_editar_mantiene_el_ajuste(new_order, pellet):
    order = new_order(adjustment=-3000)

    services.update_order(order.pk, {"lines": [{"product": pellet, "quantity": 12}]})

    assert totals(order) == (54000, 12, 53000)


def test_cambio_de_precio_solo_afecta_lineas_nuevas(new_order, pellet, make_product):
    order = new_order()
    pellet.unit_price = 4800
    pellet.save()
    other = make_product(unit_price=5000)

    services.update_order(
        order.pk, {"lines": [{"product": pellet, "quantity": 11}, {"product": other, "quantity": 1}]}
    )

    prices = dict(order.lines.values_list("product_id", "unit_price"))
    assert prices == {pellet.pk: 4500, other.pk: 5000}


def test_total_negativo_al_editar(new_order):
    with pytest.raises(OrderValidationError) as error:
        services.update_order(new_order().pk, {"adjustment": -100000})
    assert "no puede ser negativo" in error.value.errors["adjustment"][0]


def test_confirmado_no_puede_quedar_sin_fecha(new_order):
    with pytest.raises(OrderValidationError) as error:
        services.update_order(confirmed(new_order).pk, {"delivery_date": None})
    assert "delivery_date" in error.value.errors


def test_bolsa_adicional_durante_el_reparto(new_order, pellet, make_product):
    order = out_for_delivery(new_order)
    other = make_product(brand="Pellet Norte", unit_price=5000)

    services.update_order(
        order.pk,
        {
            "lines": [{"product": pellet, "quantity": 11}, {"product": other, "quantity": 2}],
            # Los demás datos se envían sin cambios: no cuentan como edición.
            "delivery_fee": order.delivery_fee,
            "address": order.address,
        },
    )

    assert totals(order) == (59500, 13, 61500)
    event = order.events.get(kind=OrderEventKind.BAGS_ADDED)
    assert event.detail["bags"] == 3
    assert [(item["product"], item["added"]) for item in event.detail["lines"]] == [
        ("Pellet Sur 15 kg", 1),
        ("Pellet Norte 15 kg", 2),
    ]


@pytest.mark.parametrize(
    "changes",
    [
        {"lines": "reduce"},
        {"lines": "remove"},
        {"delivery_fee": 0},
        {"adjustment": -1000},
        {"address": "Otra dirección"},
        {"delivery_date": date(2026, 12, 20)},
    ],
)
def test_en_reparto_no_se_reduce_ni_se_cambia_otro_dato(new_order, pellet, make_product, changes):
    other = make_product()
    order = new_order(lines=[{"product": pellet, "quantity": 10}, {"product": other, "quantity": 2}], **DELIVERY)
    order = advance(order, S.CONFIRMED, S.OUT_FOR_DELIVERY)
    if changes.get("lines") == "reduce":
        changes = {"lines": [{"product": pellet, "quantity": 9}, {"product": other, "quantity": 2}]}
    elif changes.get("lines") == "remove":
        changes = {"lines": [{"product": pellet, "quantity": 10}]}

    with pytest.raises(OrderConflict) as error:
        services.update_order(order.pk, changes)

    assert error.value.code == "add_bags_only"
    assert totals(order) == (54000, 12, 56000)
    assert not order.events.filter(kind=OrderEventKind.BAGS_ADDED).exists()


def test_reprogramado_solo_admite_fecha_y_franja(new_order, pellet):
    order = reach(new_order, S.RESCHEDULED)

    services.update_order(order.pk, {"delivery_date": date(2026, 12, 21)})
    for changes in ({"adjustment": 100}, {"lines": [{"product": pellet, "quantity": 11}]}):
        with pytest.raises(OrderConflict) as error:
            services.update_order(order.pk, changes)
        assert error.value.code == "delivery_only"


@pytest.mark.parametrize("status", [S.DELIVERED, S.FINALIZED, S.CANCELLED])
@pytest.mark.parametrize(
    "changes", [{"lines": "more"}, {"address": "Otra"}, {"adjustment": 100}, {"delivery_fee": 0}]
)
def test_desde_entregado_no_se_edita(new_order, pellet, status, changes):
    order = reach(new_order, status)
    if changes.get("lines") == "more":
        changes = {"lines": [{"product": pellet, "quantity": 11}]}

    with pytest.raises(OrderConflict) as error:
        services.update_order(order.pk, changes)

    assert error.value.code == "not_editable"


def test_campos_editables_y_transiciones_por_estado():
    assert services.editable_fields(S.OUT_FOR_DELIVERY) == ["add_bags"]
    assert services.editable_fields(S.RESCHEDULED) == ["delivery_date", "window_from", "window_to"]
    assert services.editable_fields(S.DELIVERED) == []
    assert services.allowed_transitions(S.PENDING) == [S.CONFIRMED, S.CANCELLED]
    assert services.allowed_transitions(S.FINALIZED) == []
