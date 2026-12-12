"""Verificación de stock al reservar bolsas (control-de-stock, tareas 4.1 a 4.3)."""

from datetime import date, time

import pytest

from inventory import stock
from inventory.models import Shipment, ShipmentLine
from orders import services
from orders.models import OrderEvent, OrderEventKind, OrderStatus
from orders.services import OrderConflict

S = OrderStatus
pytestmark = pytest.mark.django_db

DELIVERY = {"delivery_date": date(2026, 12, 17), "window_from": time(18), "window_to": time(21)}


@pytest.fixture
def pellet(make_product):
    return make_product(brand="Pellet Sur", stock=0)


@pytest.fixture
def andes(make_product):
    from decimal import Decimal

    return make_product(brand="Pellet Andes", weight_kg=Decimal("18"), stock=0)


@pytest.fixture
def order_of(make_customer):
    def _new(*lines, **fields):
        return services.create_order(
            customer=make_customer(),
            lines=[{"product": product, "quantity": quantity} for product, quantity in lines],
            delivery_fee=0,
            **{**DELIVERY, **fields},
        )

    return _new


def receive(product, quantity):
    shipment = Shipment.objects.create(arrival_date=date(2026, 12, 11))
    ShipmentLine.objects.create(shipment=shipment, product=product, quantity=quantity)


def available(product) -> int:
    return stock.levels([product.pk])[product.pk].available


def shortage_events(order):
    return list(OrderEvent.objects.filter(order=order, kind=OrderEventKind.STOCK_SHORTAGE).values_list("detail", flat=True))


def rejected(call) -> OrderConflict:
    with pytest.raises(OrderConflict) as exc:
        call()
    assert exc.value.code == "insufficient_stock"
    return exc.value


# --- 4.1 Cálculo de faltantes -------------------------------------------------


@pytest.mark.parametrize(
    ("increase", "available_now", "missing"),
    [
        (20, 12, 8),  # disponible positivo
        (5, 12, 0),
        (12, 12, 0),
        (1, 0, 1),  # disponible cero
        (7, 0, 7),
        (3, -4, 3),  # disponible negativo: solo cuentan las bolsas de esta operación
        (0, -4, 0),
    ],
)
def test_calculo_de_faltantes(increase, available_now, missing):
    assert services.missing_bags(increase, available_now) == missing


def test_check_stock_sin_aumentos_no_consulta(order_of, pellet, django_assert_num_queries):
    order = order_of((pellet, 1))
    with django_assert_num_queries(0):
        assert services._check_stock(order, {pellet.pk: 0}, False, "edit") == []


# --- 4.2 Confirmación ---------------------------------------------------------


def test_confirmar_con_stock_suficiente(order_of, pellet):
    receive(pellet, 20)
    order = services.transition(order_of((pellet, 20)).pk, S.CONFIRMED)

    assert order.status == S.CONFIRMED
    assert available(pellet) == 0
    assert shortage_events(order) == []


def test_confirmar_sin_stock_suficiente(order_of, pellet):
    receive(pellet, 12)
    order = order_of((pellet, 20))

    error = rejected(lambda: services.transition(order.pk, S.CONFIRMED))

    assert error.message == "No hay stock suficiente para confirmar: faltan 8 bolsas de Pellet Sur 15 kg."
    assert error.extra == {
        "shortages": [
            {"product_id": pellet.pk, "product": "Pellet Sur 15 kg", "requested": 20, "available": 12, "missing": 8}
        ]
    }
    order.refresh_from_db()
    assert order.status == S.PENDING
    assert available(pellet) == 12


def test_faltantes_de_varios_productos(order_of, pellet, andes):
    receive(pellet, 30)
    order = order_of((pellet, 20), (andes, 1))

    error = rejected(lambda: services.transition(order.pk, S.CONFIRMED))

    assert error.message == "No hay stock suficiente para confirmar: falta 1 bolsa de Pellet Andes 18 kg."
    assert [item["product_id"] for item in error.extra["shortages"]] == [andes.pk]


def test_confirmar_igual(order_of, pellet):
    receive(pellet, 12)
    order = order_of((pellet, 20))

    order = services.transition(order.pk, S.CONFIRMED, allow_shortage=True)

    assert order.status == S.CONFIRMED
    assert available(pellet) == -8
    events = list(order.events.all())
    assert [(e.kind, e.to_status) for e in events[-2:]] == [
        (OrderEventKind.STATUS_CHANGE, S.CONFIRMED),
        (OrderEventKind.STOCK_SHORTAGE, None),
    ]
    assert events[-1].detail == {
        "action": "confirm",
        "shortages": [
            {"product_id": pellet.pk, "product": "Pellet Sur 15 kg", "requested": 20, "available": 12, "missing": 8}
        ],
    }


def test_aceptar_el_faltante_cuando_ya_hay_stock(order_of, pellet):
    receive(pellet, 12)
    order = order_of((pellet, 20))
    rejected(lambda: services.transition(order.pk, S.CONFIRMED))
    receive(pellet, 50)  # entretanto llega un cargamento

    order = services.transition(order.pk, S.CONFIRMED, allow_shortage=True)

    assert order.status == S.CONFIRMED
    assert shortage_events(order) == []


def test_sin_entrega_acordada_no_pide_confirmar_igual(order_of, pellet):
    order = order_of((pellet, 20), delivery_date=None, window_from=None, window_to=None)
    with pytest.raises(OrderConflict) as exc:
        services.transition(order.pk, S.CONFIRMED)
    assert exc.value.code == "delivery_required"


def test_reconfirmar_un_reprogramado_no_verifica(order_of, pellet):
    receive(pellet, 10)
    order = order_of((pellet, 10))
    for status in (S.CONFIRMED, S.OUT_FOR_DELIVERY, S.RESCHEDULED):
        services.transition(order.pk, status)
    other = order_of((pellet, 5))
    services.transition(other.pk, S.CONFIRMED, allow_shortage=True)
    assert available(pellet) == -5

    order = services.transition(order.pk, S.CONFIRMED)

    assert order.status == S.CONFIRMED
    assert shortage_events(order) == []


def test_iniciar_el_reparto_no_verifica(order_of, pellet):
    order = order_of((pellet, 10))
    services.transition(order.pk, S.CONFIRMED, allow_shortage=True)

    order = services.transition(order.pk, S.OUT_FOR_DELIVERY)

    assert order.status == S.OUT_FOR_DELIVERY
    assert len(shortage_events(order)) == 1  # solo el de la confirmación


# --- 4.3 Edición --------------------------------------------------------------


def confirmed(order_of, *lines):
    order = order_of(*lines)
    return services.transition(order.pk, S.CONFIRMED)


def lines(*items):
    return {"lines": [{"product": product, "quantity": quantity} for product, quantity in items]}


def test_mas_bolsas_en_un_pedido_confirmado_sin_stock(order_of, pellet):
    receive(pellet, 13)
    order = confirmed(order_of, (pellet, 10))  # disponible 3

    error = rejected(lambda: services.update_order(order.pk, lines((pellet, 15))))

    assert error.message == "No hay stock suficiente para guardar el cambio: faltan 2 bolsas de Pellet Sur 15 kg."
    assert error.extra["shortages"][0] | {"product_id": None} == {
        "product_id": None,
        "product": "Pellet Sur 15 kg",
        "requested": 5,
        "available": 3,
        "missing": 2,
    }
    assert order.lines.get().quantity == 10


def test_guardar_igual(order_of, pellet):
    receive(pellet, 13)
    order = confirmed(order_of, (pellet, 10))

    services.update_order(order.pk, lines((pellet, 15)), allow_shortage=True)

    assert order.lines.get().quantity == 15
    assert available(pellet) == -2
    assert shortage_events(order) == [
        {
            "action": "edit",
            "shortages": [
                {"product_id": pellet.pk, "product": "Pellet Sur 15 kg", "requested": 5, "available": 3, "missing": 2}
            ],
        }
    ]


def test_cambiar_el_producto_de_una_linea_cuenta_como_aumento(order_of, pellet, andes):
    receive(pellet, 10)
    order = confirmed(order_of, (pellet, 10))

    error = rejected(lambda: services.update_order(order.pk, lines((andes, 10))))

    assert [(item["product_id"], item["missing"]) for item in error.extra["shortages"]] == [(andes.pk, 10)]


def test_bolsa_adicional_en_reparto_sin_stock(order_of, pellet):
    receive(pellet, 10)
    order = confirmed(order_of, (pellet, 10))
    services.transition(order.pk, S.OUT_FOR_DELIVERY)  # disponible 0

    error = rejected(lambda: services.update_order(order.pk, lines((pellet, 11))))
    assert error.message == "No hay stock suficiente para guardar el cambio: falta 1 bolsa de Pellet Sur 15 kg."
    assert not order.events.filter(kind=OrderEventKind.BAGS_ADDED).exists()

    services.update_order(order.pk, lines((pellet, 11)), allow_shortage=True)
    kinds = list(order.events.values_list("kind", flat=True))
    assert kinds[-2:] == [OrderEventKind.BAGS_ADDED, OrderEventKind.STOCK_SHORTAGE]
    assert shortage_events(order)[0]["action"] == "edit"


def test_cambios_que_no_suben_bolsas(order_of, pellet, andes):
    receive(pellet, 10)
    order = order_of((pellet, 10), (andes, 4))
    services.transition(order.pk, S.CONFIRMED, allow_shortage=True)  # andes queda en −4
    services.transition(order_of((pellet, 6)).pk, S.CONFIRMED, allow_shortage=True)  # pellet en −6
    assert (available(pellet), available(andes)) == (-6, -4)

    services.update_order(order.pk, lines((pellet, 8), (andes, 4)))  # reduce bolsas
    services.update_order(order.pk, {"address": "Los Aromos 45"}, location_pending=True)  # cambia la dirección

    order.refresh_from_db()
    assert order.address == "Los Aromos 45"
    assert order.lines.get(product=pellet).quantity == 8
    # Solo el faltante aceptado al confirmar: las ediciones no dejaron aviso.
    assert [detail["action"] for detail in shortage_events(order)] == ["confirm"]


def test_pedido_pendiente_no_verifica(order_of, pellet):
    order = order_of((pellet, 1))

    services.update_order(order.pk, lines((pellet, 50)))

    assert order.lines.get().quantity == 50
    assert shortage_events(order) == []


# --- API ----------------------------------------------------------------------

URL = "/api/orders/"


def test_api_confirmar_sin_stock_y_confirmar_igual(api, order_of, pellet):
    receive(pellet, 12)
    order = order_of((pellet, 20))
    url = f"{URL}{order.pk}/transition/"

    response = api.post(url, {"to": "CONFIRMED"}, format="json")

    assert response.status_code == 409
    assert response.json() == {
        "detail": "No hay stock suficiente para confirmar: faltan 8 bolsas de Pellet Sur 15 kg.",
        "code": "insufficient_stock",
        "shortages": [
            {"product_id": pellet.pk, "product": "Pellet Sur 15 kg", "requested": 20, "available": 12, "missing": 8}
        ],
    }

    response = api.post(url, {"to": "CONFIRMED", "allow_shortage": True}, format="json")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "CONFIRMED"
    assert body["events"][-1]["kind"] == "STOCK_SHORTAGE"
    assert body["events"][-1]["detail"]["shortages"][0]["missing"] == 8


def test_api_guardar_igual(api, order_of, pellet):
    receive(pellet, 13)
    order = confirmed(order_of, (pellet, 10))
    url = f"{URL}{order.pk}/"
    body = {"lines": [{"product": pellet.pk, "quantity": 15}]}

    response = api.patch(url, body, format="json")
    assert response.status_code == 409
    assert response.json()["shortages"][0]["missing"] == 2

    response = api.patch(url, {**body, "allow_shortage": True}, format="json")
    assert response.status_code == 200
    assert response.json()["bags"] == 15
    assert response.json()["events"][-1]["detail"]["action"] == "edit"


def test_api_crear_ignora_allow_shortage(api, make_customer, pellet):
    response = api.post(
        URL,
        {"customer": make_customer().pk, "lines": [{"product": pellet.pk, "quantity": 99}], "allow_shortage": True},
        format="json",
    )
    assert response.status_code == 201
    assert response.json()["status"] == "PENDING"


# --- 4.5 Filtro por producto --------------------------------------------------


def test_filtro_por_producto(api, order_of, pellet, andes):
    both = order_of((pellet, 10), (andes, 4))
    services.transition(both.pk, S.CONFIRMED, allow_shortage=True)
    only_pellet = order_of((pellet, 3), delivery_date=date(2026, 12, 20))
    services.transition(only_pellet.pk, S.CONFIRMED, allow_shortage=True)
    pending = order_of((pellet, 1))
    only_andes = order_of((andes, 2))
    services.transition(only_andes.pk, S.CONFIRMED, allow_shortage=True)

    def ids(**params):
        response = api.get(URL, {"product": pellet.pk, **params})
        assert response.status_code == 200
        return response.json()

    assert {o["id"] for o in ids()} == {both.pk, only_pellet.pk, pending.pk}
    confirmed_ones = ids(status="CONFIRMED,RESCHEDULED")
    assert {o["id"] for o in confirmed_ones} == {both.pk, only_pellet.pk}
    # El monto y las bolsas del pedido son los completos, no solo los de la línea filtrada.
    row = next(o for o in confirmed_ones if o["id"] == both.pk)
    assert (row["bags"], row["subtotal"]) == (14, 14 * 4500)
    assert [o["id"] for o in ids(status="CONFIRMED", **{"from": "2026-12-18", "to": "2026-12-31"})] == [only_pellet.pk]
    assert [o["id"] for o in ids(**{"to": "2026-12-17"}, status="CONFIRMED")] == [both.pk]


@pytest.mark.parametrize("value", ["abc", "-1", "1.5"])
def test_filtro_por_producto_invalido(api, value):
    response = api.get(URL, {"product": value})
    assert response.status_code == 400
    assert response.json() == {"product": ["Producto inválido."]}


def test_filtro_por_producto_sin_pedidos(api, order_of, pellet, andes):
    order_of((pellet, 1))
    assert api.get(URL, {"product": andes.pk}).json() == []
