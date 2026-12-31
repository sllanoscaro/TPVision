"""Pedidos hechos por el cliente: formulario web, resumen, aceptación y corrección
(change pedidos-por-whatsapp)."""

import json
import threading
from datetime import date, datetime, time, timedelta
from io import StringIO
from unittest import mock
from zoneinfo import ZoneInfo

import pytest
from django.core.management import CommandError, call_command
from django.db import IntegrityError, connection, transaction
from django.test import Client
from django.utils import timezone

from customers.models import ConsentSource, Customer, ShipmentNotices
from inventory.models import Shipment
from orders import services
from orders.models import Acceptance, DeliverySettings, Order, OrderEventKind, OrderStatus as S
from products.models import Product
from whatsapp import order_forms, order_summary, sending, webhook
from whatsapp.cloud_api import SendResult
from whatsapp.models import (
    AutoReplyThrottle,
    Broadcast,
    DeliveryStatus as D,
    MessageKind as K,
    OrderForm,
    OutgoingMessage,
    WhatsAppSettings,
)

from .test_sending import RecordingSender as TextSender
from .test_simulate import webhook_url  # noqa: F401
from .test_webhook import envelope, message_event

PHONE = "+56912345678"
LINK = "https://wa.me/56987654321"
URL = "/api/order-form/"
NOW = datetime(2027, 1, 4, 12, tzinfo=ZoneInfo("America/Santiago"))  # Lunes.
WINDOW = "18:00-21:00"
pytestmark = pytest.mark.django_db


class RecordingSender(TextSender):
    def send_interactive(self, phone, text, interactive):
        return self._next(phone, interactive["type"])


@pytest.fixture(autouse=True)
def setup(db, settings):
    settings.WHATSAPP_SENDER = "fake"
    contact = WhatsAppSettings.load()
    contact.admin_phone = "+56987654321"
    contact.save()
    fee = DeliverySettings.load()
    fee.delivery_fee = 2000
    fee.save()


@pytest.fixture(autouse=True)
def clock():
    """Fija la hora: `clock.return_value` la cambia."""
    with mock.patch("django.utils.timezone.now", return_value=NOW) as now:
        yield now


@pytest.fixture
def pellet(make_product):
    return make_product(brand="Pellet Sur", unit_price=4500)


@pytest.fixture
def oak(make_product, pellet):
    return make_product(brand="Roble", unit_price=6000)


@pytest.fixture
def customer(make_customer):
    return make_customer(phone=PHONE, name="Ana Rojas")


counter = iter(range(1, 10_000))


def interactive(content, phone=PHONE):
    webhook.process(
        envelope(
            {
                "messages": [
                    {
                        "from": phone.removeprefix("+"),
                        "id": f"wamid.in.{next(counter)}",
                        "timestamp": str(int(timezone.now().timestamp())),
                        "type": "interactive",
                        "interactive": content,
                    }
                ]
            }
        )
    )


def write(phone=PHONE):
    webhook.process(message_event(wamid=f"wamid.in.{next(counter)}", sender=phone.removeprefix("+")))


def request(method, form=None, data=None, *, path=URL, client=None, token=None):
    """Llama a la API pública como la página: sin sesión y solo con el token."""
    client = client or Client(enforce_csrf_checks=True)
    form = form or OrderForm.objects.last()
    headers = {"X-Order-Token": token if token is not None else str(form.token)}
    return client.generic(method, path, json_body(data), content_type="application/json", headers=headers)


def json_body(data) -> str:
    return "" if data is None else json.dumps(data)


def opened(form=None) -> dict:
    response = request("GET", form)
    assert response.status_code == 200
    return response.json()


def answer(form=None, *, bags=10, status=201, **fields):
    """Envía el formulario. `bags`: las del primer producto, o las de cada uno."""
    if not isinstance(bags, dict):
        bags = {str(Product.objects.order_by("pk").first().pk): bags}
    data = {"quantities": bags, "date": "2027-01-08", "window": WINDOW, **fields}
    response = request("POST", form, data)
    assert response.status_code == status, response.content
    return response.json()


def tap(order, action, version=None, phone=PHONE):
    id = f"order:{order.pk}:{action}:{version or order.version}"
    interactive({"type": "button_reply", "button_reply": {"id": id, "title": "x"}}, phone)


def last() -> OutgoingMessage:
    return OutgoingMessage.objects.order_by("id").last()


@pytest.fixture
def placed(customer, pellet):
    write()
    answer()
    return Order.objects.get()


# --- Modelo ----------------------------------------------------------------------


def test_la_base_rechaza_mensajes_incompletos(make_order):
    order = make_order()
    invalid = [
        {"kind": K.ORDER_SUMMARY, "interactive": {}, "text": "x", "phone": PHONE},
        {"kind": K.ORDER_SUMMARY, "order": order, "text": "x", "phone": PHONE},
        {"kind": K.ORDER_FORM, "text": "x", "phone": PHONE},
        {"kind": K.ORDER_REPLY, "text": "x"},
        {"kind": K.ORDER_REPLY, "order": order, "text": "x", "phone": PHONE},
    ]
    for fields in invalid:
        with pytest.raises(IntegrityError), transaction.atomic():
            OutgoingMessage.objects.create(**fields)
    with pytest.raises(IntegrityError), transaction.atomic():
        OrderForm.objects.create(phone=PHONE, order=order)


# --- Respuesta automática -----------------------------------------------------------


def test_quien_puede_pedir_recibe_el_enlace(pellet):
    write()

    reply = last()
    form = OrderForm.objects.get()
    assert reply.kind == K.AUTO_REPLY and LINK in reply.text and "toca el botón" in reply.text
    assert reply.interactive == {
        "type": "cta_url",
        "action": {
            "name": "cta_url",
            "parameters": {
                "display_text": "Hacer un pedido",
                "url": f"http://localhost:5173/pedir#{form.token}",
            },
        },
    }
    assert (form.phone, form.order, form.expires_at) == (PHONE, None, NOW + timedelta(hours=23))


@pytest.mark.parametrize("case", ["desactivado", "extranjero", "sin productos", "apagado"])
def test_solo_el_contacto(case, make_customer, make_product, settings):
    phone = PHONE
    make_product(is_active=case != "sin productos")
    if case == "desactivado":
        make_customer(phone=PHONE, is_active=False)
    if case == "extranjero":
        phone = "+5491122334455"
    if case == "apagado":
        settings.WHATSAPP_SENDER = "cloud"
    write(phone)
    assert last().interactive is None
    assert last().text.startswith("Hola, este número solo envía avisos automáticos. Para hacer un pedido o cualquier")
    assert not OrderForm.objects.exists()


def test_con_cloud_encendido_y_la_direccion_publica(customer, pellet, settings):
    settings.WHATSAPP_SENDER = "cloud"
    settings.WHATSAPP_ORDERS_ENABLED = True
    settings.PUBLIC_URL = "https://pellet.example"
    write()
    url = last().interactive["action"]["parameters"]["url"]
    assert url == f"https://pellet.example/pedir#{OrderForm.objects.get().token}"


@pytest.mark.parametrize(("hours", "replies"), [(22.9, 1), (23.1, 2)])
def test_con_el_enlace_vencido_responde_otra_vez(customer, pellet, clock, hours, replies):
    write()
    clock.return_value = NOW + timedelta(hours=hours)
    write()
    write()
    assert OutgoingMessage.objects.filter(kind=K.AUTO_REPLY).count() == replies
    assert opened()["status"] == "open"


def test_sin_contacto_no_se_ofrece_el_formulario(customer, pellet):
    WhatsAppSettings.objects.update(admin_phone="")
    write()
    assert not OutgoingMessage.objects.exists() and not OrderForm.objects.exists()


@pytest.mark.parametrize(
    ("minutes", "status", "replies"),
    [(60, D.DELIVERED, 2), (-60, D.DELIVERED, 1), (60, D.FAILED, 1)],
    ids=["aviso después", "aviso antes", "aviso fallido"],
)
def test_contestar_un_aviso_de_cargamento_ignora_el_limite(customer, pellet, clock, minutes, status, replies):
    write()
    broadcast = Broadcast.objects.create(
        kind="SHIPMENT", shipment=Shipment.objects.create(arrival_date=date(2027, 1, 4))
    )
    OutgoingMessage.objects.create(
        kind=K.SHIPMENT_NOTICE, broadcast=broadcast, customer=customer, phone=PHONE, template="cargamento_disponible",
        status=status, sent_at=NOW + timedelta(minutes=minutes),
    )
    clock.return_value = NOW + timedelta(hours=2)
    write()
    clock.return_value = NOW + timedelta(hours=3)
    write()
    assert OutgoingMessage.objects.filter(kind=K.AUTO_REPLY).count() == replies


# --- Datos del formulario --------------------------------------------------------------


def test_formulario_de_un_cliente_registrado(customer, pellet, oak):
    write()
    state = opened()
    assert (state["status"], state["correction"], state["contact_url"]) == ("open", False, LINK)
    form = state["form"]
    assert form["products"] == [
        {"id": pellet.pk, "label": "Pellet Sur 15 kg", "unit_price": 4500, "quantity": None},
        {"id": oak.pk, "label": "Roble 15 kg", "unit_price": 6000, "quantity": None},
    ]
    assert (form["delivery_fee"], form["adjustment"], form["new_customer"]) == (2000, 0, False)
    assert (form["first_date"], form["last_date"]) == ("2027-01-05", "2027-02-03")
    assert [window["id"] for window in form["windows"]] == list(order_forms.WINDOWS)
    assert (form["date"], form["window"], form["order_id"]) == ("", "", None)


def test_un_numero_nuevo_debe_indicar_sus_datos(pellet):
    write()
    assert opened()["form"]["new_customer"] is True


def test_no_revela_los_datos_del_cliente(placed, customer):
    first = OrderForm.objects.get()
    tap(placed, "correct")
    for form in (first, OrderForm.objects.last()):
        body = request("GET", form).content.decode()
        for private in (customer.name, customer.address, PHONE, PHONE.removeprefix("+")):
            assert private not in body


def test_se_ofrecen_todos_los_productos(customer, make_product):
    for n in range(12):
        make_product(brand=f"Marca {n:02}")
    write()
    assert len(opened()["form"]["products"]) == 12


def test_el_dia_cambia_a_medianoche_en_chile(customer, pellet, clock):
    # 23:30 del 4 de enero en Chile ya es 5 de enero en UTC.
    clock.return_value = NOW.replace(hour=23, minute=30)
    write()
    assert opened()["form"]["first_date"] == "2027-01-05"


def test_formulario_de_correccion(placed, pellet, oak):
    services.update_order(
        placed.pk,
        {
            "lines": [{"product": oak, "quantity": 3}], "window_from": time(10), "window_to": time(13),
            "delivery_fee": 0, "adjustment": -500,
        },
    )
    Product.objects.filter(pk=oak.pk).update(is_active=False, unit_price=9000)
    placed.refresh_from_db()
    tap(placed, "correct")

    assert last().kind == K.ORDER_FORM and f"pedido #{placed.pk}" in last().text and LINK in last().text
    assert last().interactive["action"]["parameters"]["display_text"] == "Abrir formulario"
    state = opened()
    form = state["form"]
    assert state["correction"] and form["order_id"] == placed.pk and not form["new_customer"]
    # Primero lo que ya está en el pedido, con su precio, aunque se haya desactivado.
    assert [(p["label"], p["unit_price"], p["quantity"]) for p in form["products"]] == [
        ("Roble 15 kg", 6000, 3), ("Pellet Sur 15 kg", 4500, None),
    ]
    assert (form["date"], form["window"]) == ("2027-01-08", "10:00-13:00")
    assert {"id": "10:00-13:00", "title": "10:00 a 13:00"} in form["windows"] and len(form["windows"]) == 5
    assert (form["delivery_fee"], form["adjustment"]) == (0, -500)

    # Y se puede guardar con ese producto y esa franja.
    answer(bags={str(oak.pk): "4"}, window="10:00-13:00")
    assert placed.lines.get().quantity == 4


def test_una_fecha_que_ya_paso_queda_vacia(placed, clock):
    clock.return_value = NOW + timedelta(days=5)
    tap(placed, "correct")
    form = opened()["form"]
    assert (form["date"], form["window"]) == ("", WINDOW)


# --- Acceso con el enlace -------------------------------------------------------------------


@pytest.mark.parametrize("token", ["", "x", "11111111-1111-1111-1111-111111111111"])
def test_un_enlace_desconocido_no_muestra_nada(customer, pellet, token, api):
    write()
    # Tampoco con la sesión del administrador (`api`) abierta en ese navegador.
    for client in (None, api):
        for method, path in (("GET", URL), ("POST", URL), ("POST", f"{URL}another/")):
            response = request(method, data={}, path=path, token=token, client=client)
            assert response.status_code == 404
            assert response.json() == {"status": "unknown", "contact_url": LINK}
            assert response["Cache-Control"] == "no-store"


def test_el_enlace_no_abre_el_resto_de_la_api(placed):
    for path in ("/api/me/", "/api/orders/", f"/api/orders/{placed.pk}/", "/api/customers/"):
        assert request("GET", path=path).status_code == 401


def test_no_usa_cookies(customer, pellet):
    write()
    response = request("GET")
    assert not response.cookies and response["Cache-Control"] == "no-store"


@pytest.mark.parametrize("case", ["apagado", "sin productos", "desactivado"])
def test_un_enlace_enviado_no_crea_pedidos_si_ya_no_puede_pedir(customer, pellet, settings, case):
    write()
    code, expected = 409, "unavailable"
    if case == "apagado":
        settings.WHATSAPP_SENDER = "cloud"
        code, expected = 404, "unknown"
    elif case == "sin productos":
        Product.objects.update(is_active=False)
    else:
        Customer.objects.update(is_active=False)
    assert request("GET").json()["status"] == expected
    assert answer(status=code)["status"] == expected
    assert not Order.objects.exists()


# --- Pedido nuevo -----------------------------------------------------------------------


def test_pedido_de_un_cliente_registrado(placed, customer, pellet):
    assert (placed.customer, placed.source, placed.status, placed.address) == (
        customer, "WHATSAPP", S.PENDING, customer.address,
    )
    assert (placed.delivery_date, placed.window_from, placed.window_to) == (date(2027, 1, 8), time(18), time(21))
    assert list(placed.lines.values_list("product", "quantity")) == [(pellet.pk, 10)]
    summary = last()
    assert (summary.kind, summary.order, summary.phone) == (K.ORDER_SUMMARY, placed, PHONE)
    assert summary.text == (
        f"Recibimos tus datos. Este es tu pedido #{placed.pk}:\n\n"
        "• 10 bolsas de Pellet Sur 15 kg: $45.000\n"
        "Despacho: $2.000\n"
        "Total: $47.000\n\n"
        "Entrega: viernes 8 de enero, de 18:00 a 21:00\n"
        "Dirección: Av. Alemania 0123, Temuco\n\n"
        "La entrega queda acordada cuando te confirmemos el pedido. "
        f"Si la dirección no es correcta, escríbenos aquí: {LINK}"
    )
    assert [button["reply"] for button in summary.interactive["action"]["buttons"]] == [
        {"id": f"order:{placed.pk}:accept:1", "title": "Es correcto"},
        {"id": f"order:{placed.pk}:correct:1", "title": "Corregir"},
    ]
    form = OrderForm.objects.get()
    assert form.data == {"quantities": {str(pellet.pk): 10}, "date": "2027-01-08", "window": WINDOW}
    assert (form.result, form.used_at) == (placed, NOW)
    assert OutgoingMessage.objects.count() == 2  # El enlace y el resumen.


NEW = {"name": " Luis Soto ", "address": "Los Aromos 45", "commune": "PLC"}


@pytest.mark.parametrize("notices", [True, False])
def test_pedido_de_un_cliente_nuevo(pellet, notices):
    write()
    answer(**NEW, notices=notices)

    customer = Customer.objects.get()
    assert (customer.name, customer.phone, customer.address, customer.commune) == (
        "Luis Soto", PHONE, "Los Aromos 45", "PLC",
    )
    assert customer.needs_review and customer.location_status == "PENDING"
    order = Order.objects.get()
    assert (order.customer, order.location_status) == (customer, "PENDING")
    data = OrderForm.objects.get().data
    assert (data["name"], data["notices"]) == ("Luis Soto", notices)
    if notices:
        assert customer.shipment_notices == ShipmentNotices.GRANTED
        assert customer.shipment_notices_source == ConsentSource.WHATSAPP_FORM
    else:
        assert customer.shipment_notices == ShipmentNotices.UNSET


def test_registrado_mientras_llenaba_el_formulario(pellet, make_customer):
    write()
    existing = make_customer(phone=PHONE, name="Luis (vecino)", address="Otra 1")
    answer(**NEW)
    assert Customer.objects.get() == existing
    order = Order.objects.get()
    assert (order.customer, order.address, existing.needs_review) == (existing, "Otra 1", False)


def test_registrado_por_otra_solicitud_a_la_vez(pellet, make_customer):
    """El cliente aparece después de validar: gana el que ya está."""
    from whatsapp import ordering

    write()
    read_customer = ordering._read_customer

    def slow(*args):
        serializer = read_customer(*args)
        make_customer(phone=PHONE, name="Primero")
        return serializer

    with mock.patch.object(ordering, "_read_customer", slow):
        answer(**NEW)
    assert Customer.objects.get().name == "Primero"
    assert Order.objects.get().customer.name == "Primero"


def test_datos_invalidos_de_un_cliente_nuevo(pellet):
    write()
    errors = answer(**{**NEW, "name": "  ", "address": None, "commune": "VILCUN"}, status=400)
    assert errors == {
        "name": ["Escribe tu nombre."],
        "address": ["Escribe tu dirección, con calle y número."],
        "commune": ["Elige tu comuna."],
    }
    assert not Customer.objects.exists() and not Order.objects.exists()
    answer(**NEW)  # El mismo enlace sigue sirviendo.
    assert Order.objects.count() == 1


def test_un_envio_repetido_muestra_el_mismo_pedido(customer, pellet):
    write()
    first = answer()
    order = Order.objects.get()
    assert first == {
        "contact_url": LINK, "correction": False, "status": "used",
        "order": {"id": order.pk, "total": 47000}, "can_order_again": True,
    }
    assert answer(bags=50, status=200) == first == opened()
    assert Order.objects.count() == 1
    assert OutgoingMessage.objects.filter(kind=K.ORDER_SUMMARY).count() == 1


@pytest.mark.django_db(transaction=True)
def test_dos_envios_a_la_vez_crean_un_pedido(make_customer, make_product):
    make_customer(phone=PHONE)
    product = make_product()
    form = order_forms.create_form(PHONE)
    barrier, codes = threading.Barrier(2), []

    def send():
        try:
            barrier.wait(timeout=10)
            data = {"quantities": {str(product.pk): 5}, "date": "2027-01-08", "window": WINDOW}
            codes.append(request("POST", form, data).status_code)
        finally:
            connection.close()

    threads = [threading.Thread(target=send) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)
    assert sorted(codes) == [200, 201]
    assert Order.objects.count() == 1
    assert OutgoingMessage.objects.filter(kind=K.ORDER_SUMMARY).count() == 1


def test_hacer_otro_pedido(placed, clock):
    first = OrderForm.objects.get()
    clock.return_value = NOW + timedelta(hours=1)
    tokens = {request("POST", first, path=f"{URL}another/").json()["token"] for _ in range(2)}
    second = OrderForm.objects.get(token=tokens.pop())
    assert not tokens  # Repetir el toque entrega el mismo enlace.
    assert (second.phone, second.expires_at) == (PHONE, first.expires_at)
    assert OutgoingMessage.objects.count() == 2  # Sin mensajes nuevos.
    answer(second)
    assert Order.objects.count() == 2


def test_no_hay_otro_pedido_desde_un_enlace_sin_usar_vencido_o_de_correccion(placed, clock):
    first = OrderForm.objects.get()
    tap(placed, "correct")
    correction = OrderForm.objects.last()
    another = f"{URL}another/"
    assert request("POST", correction, path=another).status_code == 409  # Sin usar.
    assert answer(correction, bags=12)["can_order_again"] is False
    assert request("POST", correction, path=another).status_code == 409
    clock.return_value = NOW + timedelta(hours=23)
    assert opened(first)["can_order_again"] is False
    assert request("POST", first, path=another).status_code == 409
    assert OrderForm.objects.count() == 2


def test_enlace_vencido(customer, pellet, clock):
    write()
    clock.return_value = NOW + timedelta(hours=23)
    assert opened() == {"contact_url": LINK, "correction": False, "status": "expired"}
    assert answer(status=409)["status"] == "expired"
    assert not Order.objects.exists()


BAGS = "Escribe un número entero, hasta 999 bolsas."
NO_BAGS = "Indica cuántas bolsas quieres de al menos un producto."


@pytest.mark.parametrize(
    "value", ["2.5", "-3", "1000", "diez", "٣", 2.5, True, [1], "9" * 5000],
    ids=["decimal", "negativo", "muchas", "texto", "otros dígitos", "número decimal", "booleano", "lista", "largo"],
)
def test_bolsas_que_no_valen(customer, pellet, value):
    write()
    assert answer(bags=value, status=400) == {"quantities": {str(pellet.pk): [BAGS]}}
    assert not Order.objects.exists() and OrderForm.objects.get().used_at is None


@pytest.mark.parametrize("bags", ["", "0", None, {}, {"x": 5}])
def test_sin_bolsas(customer, pellet, bags):
    write()
    assert answer(bags=bags, status=400) == {"quantities": [NO_BAGS]}


@pytest.mark.parametrize(
    ("fields", "field"),
    [
        ({"date": "2027-01-04"}, "date"),
        ({"date": "2027-02-04"}, "date"),
        ({"date": "mañana"}, "date"),
        ({"date": None}, "date"),
        ({"window": "10:00-13:00"}, "window"),
        ({"window": ["x"]}, "window"),
    ],
)
def test_entrega_que_no_vale(customer, pellet, fields, field):
    write()
    assert set(answer(**fields, status=400)) == {field}
    assert not Order.objects.exists()


@pytest.mark.parametrize("data", [None, [], "x", {"quantities": "x"}])
def test_un_cuerpo_cualquiera_no_crea_un_pedido(customer, pellet, data):
    write()
    assert request("POST", data=data).status_code == 400
    assert not Order.objects.exists()


def test_producto_desactivado_entretanto(customer, pellet, oak):
    write()
    Product.objects.filter(pk=pellet.pk).update(is_active=False)
    errors = answer(bags={str(pellet.pk): 10, str(oak.pk): 4, "99999": 1}, status=400)
    assert errors == {
        "quantities": {
            str(pellet.pk): ["Pellet Sur 15 kg ya no está disponible. Deja sus bolsas en 0."],
            "99999": ["Este producto ya no está disponible. Deja sus bolsas en 0."],
        }
    }
    answer(bags={str(pellet.pk): 0, str(oak.pk): "4"})
    assert Order.objects.get().lines.get().product == oak


def test_cuarto_pedido_pendiente(customer, pellet):
    for _ in range(3):
        answer(order_forms.create_form(PHONE))
    fourth = order_forms.create_form(PHONE)
    body = answer(fourth, status=409)
    assert body["code"] == "limit" and "3 pedidos por confirmar" in body["detail"]
    assert Order.objects.count() == 3
    # Cuando se confirma uno, el mismo enlace sirve.
    services.transition(Order.objects.first().pk, S.CONFIRMED)
    answer(fourth)
    assert Order.objects.count() == 4


def test_precio_que_cambio_con_el_formulario_abierto(customer, pellet):
    write()
    Product.objects.update(unit_price=5000)
    assert answer()["order"]["total"] == 52000
    assert "Total: $52.000" in last().text


# --- Resumen ------------------------------------------------------------------------------


def test_resumen_con_varios_productos_ajuste_y_sin_fecha(placed, pellet, oak):
    services.update_order(
        placed.pk,
        {
            "lines": [{"product": pellet, "quantity": 1}, {"product": oak, "quantity": 2}],
            "adjustment": -1500, "delivery_date": None, "window_from": None, "window_to": None,
        },
    )
    placed.refresh_from_db()
    text = order_summary.summary_text(placed)
    assert "• 1 bolsa de Pellet Sur 15 kg: $4.500\n• 2 bolsas de Roble 15 kg: $12.000\n" in text
    assert "Descuento: -$1.500\nTotal: $17.000" in text and "Entrega: por acordar" in text


def test_un_resumen_largo_cabe_en_el_limite_de_meta(placed, make_product):
    lines = [{"product": make_product(brand=f"{n} " + "Larga " * 7), "quantity": 999} for n in range(10)]
    services.update_order(placed.pk, {"lines": lines, "address": "D" * 60}, location_pending=True)
    placed.refresh_from_db()
    text = order_summary.summary_text(placed)
    assert len(text) <= 1024 and text.count("•") == 10 and "bolsas de 0 Larga" in text
    assert "15 kg:" not in text and "Total: " in text and LINK in text


# --- Aceptación y corrección -----------------------------------------------------------------


def test_aceptar_y_repetir(placed):
    tap(placed, "accept")
    tap(placed, "accept")
    placed.refresh_from_db()
    assert (placed.acceptance, placed.status) == (Acceptance.CURRENT, S.PENDING)
    thanks = OutgoingMessage.objects.get(kind=K.ORDER_REPLY).text
    assert thanks == f"Gracias, recibimos tu pedido #{placed.pk}. Te avisaremos por aquí cuando esté confirmado."
    assert placed.events.filter(kind=OrderEventKind.CUSTOMER_ACCEPTED).count() == 1


@pytest.mark.parametrize("action", ["accept", "correct"])
def test_boton_de_un_resumen_anterior(placed, action):
    services.update_order(placed.pk, {"delivery_date": date(2027, 1, 9)})
    tap(placed, action, version=1)
    placed.refresh_from_db()
    assert placed.acceptance == Acceptance.NONE
    assert last().kind == K.ORDER_SUMMARY and last().params == {"version": 2}
    assert last().text.startswith("Tu pedido cambió y el resumen anterior ya no vale. Este es tu pedido")
    assert "sábado 9 de enero" in last().text


def test_confirmado_se_acepta_pero_no_se_corrige(placed):
    services.transition(placed.pk, S.CONFIRMED)
    tap(placed, "accept")
    placed.refresh_from_db()
    assert placed.acceptance == Acceptance.CURRENT and "Te avisaremos" not in last().text
    tap(placed, "correct")
    assert last().kind == K.ORDER_REPLY and "ya no se puede cambiar" in last().text and LINK in last().text


@pytest.mark.parametrize("case", ["cancelado", "confirmado y cambiado"])
def test_otros_casos_reciben_el_contacto(placed, case):
    services.transition(placed.pk, S.CONFIRMED)
    if case == "cancelado":
        services.transition(placed.pk, S.CANCELLED)
    else:
        services.update_order(placed.pk, {"adjustment": -500})
    for action in ("accept", "correct"):
        tap(placed, action, version=1)
        assert last().kind == K.ORDER_REPLY and LINK in last().text
    placed.refresh_from_db()
    assert placed.acceptance == Acceptance.NONE


def test_boton_desde_otro_celular(placed, make_customer):
    make_customer(phone="+56911112222")
    for phone in ("+56911112222", "+56933334444"):
        tap(placed, "accept", phone=phone)
        assert last().phone == phone and "pedido #" not in last().text
    placed.refresh_from_db()
    assert placed.accepted_version is None


def test_los_botones_no_gastan_la_respuesta_automatica(placed):
    AutoReplyThrottle.objects.all().delete()
    tap(placed, "accept")
    assert not AutoReplyThrottle.objects.exists()
    write()
    assert last().kind == K.AUTO_REPLY


def test_un_boton_desconocido_es_un_mensaje_cualquiera(customer):
    interactive({"type": "button_reply", "button_reply": {"id": "otro", "title": "Hola"}})
    assert last().kind == K.AUTO_REPLY


def test_corregir_bolsas_y_productos(placed, pellet, oak):
    tap(placed, "accept")
    tap(placed, "correct")
    answer(bags={str(pellet.pk): "", str(oak.pk): "5"}, date="2027-01-09")
    placed.refresh_from_db()
    assert list(placed.lines.values_list("product", "quantity")) == [(oak.pk, 5)]
    assert (placed.status, placed.version, placed.acceptance) == (S.PENDING, 2, Acceptance.OUTDATED)
    assert Order.objects.count() == 1
    assert last().text.startswith("Corregimos tu pedido.") and last().params == {"version": 2}
    assert placed.events.last().kind == OrderEventKind.CUSTOMER_CORRECTED


def test_corregir_sin_cambios(placed):
    tap(placed, "accept")
    tap(placed, "correct")
    answer()
    placed.refresh_from_db()
    assert (placed.version, placed.acceptance) == (1, Acceptance.CURRENT)
    assert last().text.startswith("Tu pedido sigue igual.")


def test_correccion_con_datos_invalidos(placed):
    tap(placed, "correct")
    answer(bags="", status=400)
    placed.refresh_from_db()
    assert placed.version == 1 and opened()["status"] == "open"


@pytest.mark.parametrize("status", [S.CONFIRMED, S.CANCELLED])
def test_confirmado_o_cancelado_mientras_corregia(placed, status):
    tap(placed, "correct")
    services.transition(placed.pk, status)
    sent = OutgoingMessage.objects.count()
    assert answer(bags=50, status=409)["status"] == "closed" == opened()["status"]
    assert placed.lines.get().quantity == 10
    assert OutgoingMessage.objects.count() == sent


def test_modificado_mientras_corregia(placed, pellet):
    tap(placed, "correct")
    services.update_order(placed.pk, {"lines": [{"product": pellet, "quantity": 7}]})
    for _ in range(2):
        assert answer(bags=50, status=409)["status"] == "changed" == opened()["status"]
    assert placed.lines.get().quantity == 7
    # Recibe el resumen vigente una sola vez, aunque insista.
    assert last().text.startswith("Tu pedido cambió") and "7 bolsas" in last().text
    assert OutgoingMessage.objects.filter(kind=K.ORDER_SUMMARY).count() == 2


def test_el_pedido_paso_a_otro_celular_mientras_corregia(placed):
    tap(placed, "correct")
    Customer.objects.update(phone="+56911112222")
    assert answer(bags=50, status=409)["status"] == "closed"
    assert placed.lines.get().quantity == 10


def test_correccion_repetida(placed):
    tap(placed, "correct")
    form = OrderForm.objects.last()
    body = answer(form, bags=12)
    assert body["correction"] and body["order"] == {"id": placed.pk, "total": 56000}
    assert answer(form, bags=50, status=200) == body
    assert placed.lines.get().quantity == 12


def test_sin_contacto_los_mensajes_salen_sin_enlace(placed):
    WhatsAppSettings.objects.update(admin_phone="")
    tap(placed, "correct")
    assert last().kind == K.ORDER_FORM and "wa.me" not in last().text
    assert "wa.me" not in order_summary.summary_text(placed)


# --- Envío -------------------------------------------------------------------------------------


def test_el_resumen_se_envia_antes_que_el_aviso_de_confirmacion(placed):
    services.transition(placed.pk, S.CONFIRMED)
    transient = SendResult(transient=True, error_code="130429", reason="x")
    sender = RecordingSender(SendResult(wamid="a"), transient)
    sending.run_once(sender)
    assert [call[1] for call in sender.calls] == ["cta_url", "button"]
    assert sending.run_once(sender) == 0  # La confirmación espera el reintento del resumen.
    OutgoingMessage.objects.filter(status=D.PENDING).update(next_attempt_at=NOW - timedelta(seconds=1))
    sending.run_once(sender)
    sending.run_once(sender)
    assert [call[1] for call in sender.calls[2:]] == ["button", "pedido_confirmado"]


def test_si_meta_rechaza_el_boton_sale_el_enlace_escrito_una_vez(customer, pellet):
    write()
    rejected = SendResult(error_code="131009", reason="Parámetro no válido.")
    sending.run_once(RecordingSender(rejected))
    button, text = OutgoingMessage.objects.order_by("id")
    assert (button.status, text.kind, text.interactive) == (D.FAILED, K.AUTO_REPLY, None)
    assert order_forms.form_url(OrderForm.objects.get()) in text.text and text.text.endswith(LINK)
    assert "toca el botón" not in text.text
    sending.run_once(RecordingSender(rejected))
    assert OutgoingMessage.objects.count() == 2


def test_rechazo_del_boton_de_una_correccion(placed):
    sending.run_once(RecordingSender())
    tap(placed, "correct")
    sending.run_once(RecordingSender(SendResult(error_code="100", reason="x")))
    assert last().text.endswith(order_forms.form_url(OrderForm.objects.last())) and LINK in last().text


def test_un_celular_que_no_recibe_mensajes_no_genera_otro(customer, pellet):
    write()
    sending.run_once(RecordingSender(SendResult(error_code="131026", reason="x")))
    assert OutgoingMessage.objects.count() == 1


# --- API y simulador ---------------------------------------------------------------------------


def test_los_resumenes_aparecen_en_los_avisos_del_pedido(api, placed):
    services.transition(placed.pk, S.CONFIRMED)
    tap(placed, "accept")
    body = api.get(f"/api/orders/{placed.pk}/notifications/").json()
    assert [(item["kind"], item["to_status"], item["version"]) for item in body] == [
        ("ORDER_STATUS", "CONFIRMED", None),
        ("ORDER_SUMMARY", "", 1),
    ]


@pytest.mark.django_db(transaction=True)
def test_simular_un_pedido_completo(webhook_url, make_product, clock):  # noqa: F811
    clock.side_effect = lambda: datetime.now(tz=ZoneInfo("UTC"))
    make_product(brand="Pellet Sur")

    def simulate(*args):
        call_command("whatsapp_simulate", "--url", webhook_url, *args)

    def link():
        out = StringIO()
        call_command("whatsapp_simulate", "form", "9 1234 5678", stdout=out)
        return OrderForm.objects.get(token=out.getvalue().strip().partition("/pedir#")[2])

    with pytest.raises(CommandError, match="No hay un formulario"):
        link()
    day = (timezone.localdate() + timedelta(days=2)).isoformat()
    simulate("message", "9 1234 5678", "Hola")
    answer(link(), **NEW, date=day)
    order = Order.objects.get()
    simulate("tap", "9 1234 5678", "correct")
    answer(link(), bags=15, date=day)
    simulate("tap", "9 1234 5678", "accept")
    order.refresh_from_db()
    assert (order.lines.get().quantity, order.version, order.acceptance) == (15, 2, Acceptance.CURRENT)
