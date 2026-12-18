import pytest

from orders.models import DeliverySettings, Order

URL = "/api/orders/"
FEE_URL = "/api/settings/delivery-fee/"
DELIVERY = {"delivery_date": "2026-12-17", "window_from": "18:00", "window_to": "21:00"}

pytestmark = pytest.mark.django_db


@pytest.fixture
def customer(make_customer):
    return make_customer(name="María José Pérez", address="Av. Alemania 0123", commune="TEMUCO")


@pytest.fixture
def pellet(make_product):
    return make_product(brand="Pellet Sur", unit_price=4500)


@pytest.fixture
def create(api, customer, pellet):
    def _create(**fields):
        body = {"customer": customer.pk, "lines": [{"product": pellet.pk, "quantity": 10}], **fields}
        response = api.post(URL, body, format="json")
        assert response.status_code == 201, response.json()
        return response.json()

    return _create


def detail(order_id: int, suffix: str = "") -> str:
    return f"{URL}{order_id}/{suffix}"


def move(api, order_id: int, *statuses: str):
    for to in statuses:
        response = api.post(detail(order_id, "transition/"), {"to": to}, format="json")
        assert response.status_code == 200, response.json()
    return response.json()


# --- Creación ----------------------------------------------------------------


def test_crear_pedido_devuelve_totales_reglas_e_historial(api, create, customer):
    DeliverySettings.objects.filter(pk=1).update(delivery_fee=2000)

    order = create(adjustment=-3000)

    assert order["status"] == "PENDING"
    assert order["customer"]["name"] == "María José Pérez"
    assert (order["address"], order["commune"]) == ("Av. Alemania 0123", "TEMUCO")
    assert (order["subtotal"], order["delivery_fee"], order["adjustment"], order["total"]) == (
        45000,
        2000,
        -3000,
        44000,
    )
    assert order["bags"] == 10
    assert order["allowed_transitions"] == ["CONFIRMED", "CANCELLED"]
    assert "lines" in order["editable_fields"]
    assert order["lines"][0] | {"id": None} == {
        "id": None,
        "product": order["lines"][0]["product"],
        "product_label": "Pellet Sur 15 kg",
        "quantity": 10,
        "unit_price": 4500,
        "line_total": 45000,
    }
    assert [(e["from_status"], e["to_status"]) for e in order["events"]] == [(None, "PENDING")]


def test_el_precio_lo_pone_el_servidor(api, create, pellet):
    order = create(lines=[{"product": pellet.pk, "quantity": 2, "unit_price": 1}])

    assert order["lines"][0]["unit_price"] == 4500
    assert order["subtotal"] == 9000


def test_producto_inexistente(api, customer):
    response = api.post(URL, {"customer": customer.pk, "lines": [{"product": 999, "quantity": 1}]}, format="json")

    assert response.status_code == 400
    assert response.json()["lines"]["0"]["product"] == ["El producto elegido no existe."]


@pytest.mark.parametrize(
    ("body", "field", "message"),
    [
        ({"customer": None}, "customer", "Elige un cliente."),
        ({"customer": "__omit__"}, "customer", "Elige un cliente."),
        ({"lines": []}, "lines", "Agrega al menos un producto."),
        ({"lines": "__omit__"}, "lines", "Agrega al menos un producto."),
        ({"commune": "OSORNO"}, "commune", None),
        ({"delivery_fee": -1}, "delivery_fee", "no puede ser negativo"),
        ({"adjustment": 10.5}, "adjustment", "sin decimales"),
        ({"adjustment": -100000}, "adjustment", "El total no puede ser negativo"),
        ({"window_from": "21:00", "window_to": "18:00"}, "window_to", "franja no es válida"),
    ],
)
def test_errores_de_validacion_en_espanol(api, customer, pellet, body, field, message):
    data = {"customer": customer.pk, "lines": [{"product": pellet.pk, "quantity": 1}], **body}
    data = {key: value for key, value in data.items() if value != "__omit__"}

    response = api.post(URL, data, format="json")

    assert response.status_code == 400
    assert field in response.json()
    if message:
        assert message in response.json()[field][0]
    assert not Order.objects.exists()


@pytest.mark.parametrize("quantity", [0, -1, 1.5, "", None, "dos"])
def test_cantidad_invalida(api, customer, pellet, quantity):
    response = api.post(
        URL, {"customer": customer.pk, "lines": [{"product": pellet.pk, "quantity": quantity}]}, format="json"
    )

    assert response.status_code == 400
    assert "cantidad" in response.json()["lines"]["0"]["quantity"][0]


def test_producto_repetido(api, customer, pellet):
    line = {"product": pellet.pk, "quantity": 1}

    response = api.post(URL, {"customer": customer.pk, "lines": [line, line]}, format="json")

    assert response.status_code == 400
    assert "modifica la cantidad" in response.json()["lines"][0]


def test_cliente_desactivado(api, customer, pellet):
    customer.is_active = False
    customer.save()

    response = api.post(URL, {"customer": customer.pk, "lines": [{"product": pellet.pk, "quantity": 1}]}, format="json")

    assert response.status_code == 400
    assert "desactivado" in response.json()["customer"][0]


def test_editar_cliente_no_cambia_pedidos_existentes(api, create, customer):
    order = create()

    api.patch(f"/api/customers/{customer.pk}/", {"address": "Nueva 999", "commune": "PLC", "location_pending": True}, format="json")

    assert api.get(detail(order["id"])).json()["address"] == "Av. Alemania 0123"
    assert create()["address"] == "Nueva 999"


# --- Lista y filtros -------------------------------------------------------


def test_lista_ordenada_por_fecha_de_entrega_y_sin_fecha_al_final(api, create):
    sin_fecha = create()
    tarde = create(delivery_date="2026-12-20")
    temprano = create(delivery_date="2026-12-15")

    ids = [order["id"] for order in api.get(URL).json()]

    assert ids == [temprano["id"], tarde["id"], sin_fecha["id"]]


def test_lista_incluye_lo_que_muestra_la_pantalla(api, create):
    create(**DELIVERY)
    item = api.get(URL).json()[0]
    expected = {"customer", "commune", "delivery_date", "window_from", "window_to", "bags", "total", "status", "is_paid"}
    assert expected <= set(item)


def test_filtrar_por_estado(api, create):
    pending = create(**DELIVERY)
    confirmed = create(**DELIVERY)
    move(api, confirmed["id"], "CONFIRMED")
    cancelled = create()
    move(api, cancelled["id"], "CANCELLED")

    def ids(params):
        return {order["id"] for order in api.get(URL, params).json()}

    assert ids({"status": "CONFIRMED"}) == {confirmed["id"]}
    assert ids({"status": "PENDING,CANCELLED"}) == {pending["id"], cancelled["id"]}


def test_filtrar_por_fecha_de_entrega(api, create):
    manana = create(delivery_date="2026-12-11")
    create(delivery_date="2026-12-12")
    create()

    response = api.get(URL, {"from": "2026-12-11", "to": "2026-12-11"})

    assert [order["id"] for order in response.json()] == [manana["id"]]


def test_filtrar_por_cliente(api, create, make_customer, pellet):
    mine = create()
    other = make_customer(name="Otro")
    api.post(URL, {"customer": other.pk, "lines": [{"product": pellet.pk, "quantity": 1}]}, format="json")

    assert [order["id"] for order in api.get(URL, {"customer": mine["customer"]["id"]}).json()] == [mine["id"]]


@pytest.mark.parametrize(
    ("params", "field"),
    [({"status": "PERDIDO"}, "status"), ({"from": "11-12-2026"}, "from"), ({"customer": "x"}, "customer")],
)
def test_filtros_invalidos(api, params, field):
    response = api.get(URL, params)
    assert response.status_code == 400
    assert field in response.json()


# --- Transiciones y pago -------------------------------------------------


def test_transicion_permitida(api, create):
    order = create(**DELIVERY)

    body = move(api, order["id"], "CONFIRMED", "OUT_FOR_DELIVERY")

    assert body["status"] == "OUT_FOR_DELIVERY"
    assert body["allowed_transitions"] == ["DELIVERED", "RESCHEDULED"]
    assert body["editable_fields"] == ["add_bags"]
    assert [e["to_status"] for e in body["events"]] == ["PENDING", "CONFIRMED", "OUT_FOR_DELIVERY"]


def test_transicion_no_permitida_responde_409(api, create):
    order = create()

    response = api.post(detail(order["id"], "transition/"), {"to": "DELIVERED"}, format="json")

    assert response.status_code == 409
    assert response.json() == {
        "detail": "La transición no está permitida: no se puede pasar de Pendiente a Entregado.",
        "code": "transition_not_allowed",
    }


def test_confirmar_sin_entrega_responde_409(api, create):
    response = api.post(detail(create()["id"], "transition/"), {"to": "CONFIRMED"}, format="json")

    assert response.status_code == 409
    assert response.json()["code"] == "delivery_required"


def test_estado_desconocido_responde_400(api, create):
    response = api.post(detail(create()["id"], "transition/"), {"to": "PERDIDO"}, format="json")

    assert response.status_code == 400
    assert "Estado desconocido" in response.json()["to"][0]


def test_entregar_un_pedido_pagado_lo_finaliza(api, create):
    order = create(**DELIVERY)
    move(api, order["id"], "CONFIRMED", "OUT_FOR_DELIVERY")
    assert api.post(detail(order["id"], "payment/"), {"is_paid": True}, format="json").json()["is_paid"]

    body = move(api, order["id"], "DELIVERED")

    assert body["status"] == "FINALIZED"
    assert body["delivered_at"] is not None
    assert body["allowed_transitions"] == []
    assert body["editable_fields"] == []


def test_pago_en_cancelado_responde_409(api, create):
    order = create()
    move(api, order["id"], "CANCELLED")

    response = api.post(detail(order["id"], "payment/"), {"is_paid": True}, format="json")

    assert response.status_code == 409
    assert response.json()["code"] == "payment_locked"


def test_cancelar_pagado_responde_409(api, create):
    order = create()
    api.post(detail(order["id"], "payment/"), {"is_paid": True}, format="json")

    response = api.post(detail(order["id"], "transition/"), {"to": "CANCELLED"}, format="json")

    assert response.status_code == 409
    assert "desmarca el pago" in response.json()["detail"]


# --- Edición -----------------------------------------------------------------


def test_patch_con_lineas_anidadas(api, create, pellet, make_product):
    order = create(adjustment=-1000)
    other = make_product(unit_price=5000)

    response = api.patch(
        detail(order["id"]),
        {"lines": [{"product": pellet.pk, "quantity": 2}, {"product": other.pk, "quantity": 1}], "delivery_fee": 0},
        format="json",
    )

    assert response.status_code == 200
    body = response.json()
    assert (body["subtotal"], body["bags"], body["total"]) == (14000, 3, 13000)


def test_patch_no_cambia_el_cliente(api, create, make_customer):
    order = create()
    other = make_customer(name="Otra")

    response = api.patch(detail(order["id"]), {"customer": other.pk}, format="json")

    assert response.status_code == 400
    assert "no se puede cambiar" in response.json()["customer"][0]


def test_bolsas_agregadas_en_reparto_quedan_en_el_historial(api, create, pellet):
    order = create(**DELIVERY)
    move(api, order["id"], "CONFIRMED", "OUT_FOR_DELIVERY")

    response = api.patch(detail(order["id"]), {"lines": [{"product": pellet.pk, "quantity": 11}]}, format="json")

    assert response.status_code == 200
    event = response.json()["events"][-1]
    assert event["kind"] == "BAGS_ADDED"
    assert event["detail"]["bags"] == 1


def test_reducir_en_reparto_responde_409(api, create, pellet):
    order = create(**DELIVERY)
    move(api, order["id"], "CONFIRMED", "OUT_FOR_DELIVERY")

    response = api.patch(detail(order["id"]), {"lines": [{"product": pellet.pk, "quantity": 9}]}, format="json")

    assert response.status_code == 409
    assert response.json()["code"] == "add_bags_only"


def test_no_se_puede_eliminar_un_pedido(api, create):
    order = create()

    response = api.delete(detail(order["id"]))

    assert response.status_code == 405
    assert response.json()["detail"] == 'Método "DELETE" no permitido.'
    assert Order.objects.filter(pk=order["id"]).exists()


def test_put_no_esta_disponible(api, create):
    assert api.put(detail(create()["id"]), {}, format="json").status_code == 405


# --- Cargo por despacho ---------------------------------------------------


def test_cargo_por_despacho_configurable(api, create):
    assert api.get(FEE_URL).json()["delivery_fee"] == 0
    old = create()

    response = api.put(FEE_URL, {"delivery_fee": 2500}, format="json")

    assert response.status_code == 200
    assert response.json()["delivery_fee"] == 2500
    assert create()["delivery_fee"] == 2500
    assert api.get(detail(old["id"])).json()["delivery_fee"] == 0


@pytest.mark.parametrize("value", [-1, 10.5, "", None])
def test_cargo_por_despacho_invalido(api, value):
    response = api.put(FEE_URL, {"delivery_fee": value}, format="json")

    assert response.status_code == 400
    assert "delivery_fee" in response.json()
    assert DeliverySettings.load().delivery_fee == 0


# --- Acceso ------------------------------------------------------------------


ENDPOINTS = [
    ("get", URL),
    ("post", URL),
    ("get", "{id}/"),
    ("patch", "{id}/"),
    ("post", "{id}/transition/"),
    ("post", "{id}/payment/"),
    ("get", FEE_URL),
    ("put", FEE_URL),
]


@pytest.mark.parametrize(("method", "path"), ENDPOINTS)
def test_sin_sesion_responde_401_y_sin_autorizacion_403(
    anon_api, forbidden_api, create, method, path
):
    order = create()
    url = detail(order["id"], path.removeprefix("{id}/")) if path.startswith("{id}") else path
    body = {"to": "CANCELLED", "is_paid": True, "delivery_fee": 5000}

    assert getattr(anon_api, method)(url, body, format="json").status_code == 401
    assert getattr(forbidden_api, method)(url, body, format="json").status_code == 403
    assert Order.objects.get(pk=order["id"]).status == "PENDING"
    assert DeliverySettings.load().delivery_fee == 0
