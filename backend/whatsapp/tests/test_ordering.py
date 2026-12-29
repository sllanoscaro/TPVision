"""Pedidos hechos por el cliente: formulario, resumen, aceptación y corrección
(change pedidos-por-whatsapp)."""

import json
from datetime import date, datetime, time, timedelta
from unittest import mock
from zoneinfo import ZoneInfo

import pytest
from django.core.management import CommandError, call_command
from django.db import IntegrityError, transaction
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
    InboundMessage,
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


def interactive(content, phone=PHONE, wamid=None):
    webhook.process(
        envelope(
            {
                "messages": [
                    {
                        "from": phone.removeprefix("+"),
                        "id": wamid or f"wamid.in.{next(counter)}",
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


def answer(form=None, *, phone=PHONE, wamid=None, **fields):
    form = form or OrderForm.objects.last()
    data = {"token": str(form.token), "q1": "10", "date": "2027-01-08", "window": WINDOW, **fields}
    reply = {"name": "flow", "body": "Sent", "response_json": json.dumps(data)}
    interactive({"type": "nfm_reply", "nfm_reply": reply}, phone, wamid)


def tap(order, action, version=None, phone=PHONE):
    id = f"order:{order.pk}:{action}:{version or order.version}"
    interactive({"type": "button_reply", "button_reply": {"id": id, "title": "x"}}, phone)


def last() -> OutgoingMessage:
    return OutgoingMessage.objects.order_by("id").last()


def flow_data(message=None) -> dict:
    parameters = (message or last()).interactive["action"]["parameters"]
    return json.loads(parameters["flow_action_payload"]["data"])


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


def test_cliente_registrado_recibe_el_formulario(customer, pellet, oak):
    write()

    reply = last()
    parameters = reply.interactive["action"]["parameters"]
    assert reply.kind == K.AUTO_REPLY and LINK in reply.text and "toca el botón" in reply.text
    assert (parameters["flow_cta"], parameters["flow_action_payload"]["screen"]) == ("Hacer un pedido", "PRODUCTS")
    data = flow_data()
    assert parameters["flow_token"] == data["token"] == str(OrderForm.objects.get().token)
    assert (data["name1"], data["price1"], data["fee"]) == ("Pellet Sur 15 kg", "$4.500 por bolsa", "Despacho: $2.000")
    assert [data[f"visible{n}"] for n in range(1, 11)] == [True, True] + [False] * 8
    assert (data["min_date"], data["max_date"], data["more_visible"]) == ("2027-01-05", "2027-02-03", False)
    assert [window["id"] for window in data["windows"]] == list(order_forms.WINDOWS)
    assert (data["quantities"], data["delivery"]) == ({}, {})
    assert "customer" not in data
    assert "mode" not in parameters


def test_numero_nuevo_recibe_el_formulario_con_sus_datos(pellet, settings):
    settings.WHATSAPP_NEW_CUSTOMER_FLOW_ID = "222"
    write()
    assert last().interactive["action"]["parameters"]["flow_id"] == "222"
    assert flow_data()["customer"] == {}


@pytest.mark.parametrize("case", ["desactivado", "extranjero", "sin productos", "sin configurar"])
def test_solo_el_contacto(case, make_customer, make_product, settings):
    phone = PHONE
    make_product(is_active=case != "sin productos")
    if case == "desactivado":
        make_customer(phone=PHONE, is_active=False)
    if case == "extranjero":
        phone = "+5491122334455"
    if case == "sin configurar":
        settings.WHATSAPP_SENDER = "cloud"
        settings.WHATSAPP_ORDER_FLOW_ID = "111"
        settings.WHATSAPP_NEW_CUSTOMER_FLOW_ID = ""
    write(phone)
    assert last().interactive is None
    assert last().text.startswith("Hola, este número solo envía avisos automáticos. Para hacer un pedido o cualquier")
    assert not OrderForm.objects.exists()


def test_con_cloud_configurado_y_en_borrador(customer, pellet, settings):
    settings.WHATSAPP_SENDER = "cloud"
    settings.WHATSAPP_ORDER_FLOW_ID, settings.WHATSAPP_NEW_CUSTOMER_FLOW_ID = "111", "222"
    settings.WHATSAPP_FLOW_MODE = "draft"
    write()
    parameters = last().interactive["action"]["parameters"]
    assert (parameters["flow_id"], parameters["mode"]) == ("111", "draft")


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


def test_mas_de_diez_productos(customer, make_product):
    for n in range(12):
        make_product(brand=f"Marca {n:02}")
    write()
    data = flow_data()
    assert data["name10"] == "Marca 09 15 kg" and data["visible10"] and data["more_visible"]
    assert len(OrderForm.objects.get().products) == 10


def test_el_dia_cambia_a_medianoche_en_chile(customer, pellet, clock):
    # 23:30 del 4 de enero en Chile ya es 5 de enero en UTC.
    clock.return_value = NOW.replace(hour=23, minute=30)
    write()
    assert flow_data()["min_date"] == "2027-01-05"


def test_formulario_de_correccion(placed, pellet, oak, make_product):
    services.update_order(
        placed.pk,
        {"lines": [{"product": oak, "quantity": 3}], "window_from": time(10), "window_to": time(13), "delivery_fee": 0},
    )
    Product.objects.filter(pk=oak.pk).update(is_active=False, unit_price=9000)
    placed.refresh_from_db()
    tap(placed, "correct")

    assert last().interactive["action"]["parameters"]["flow_cta"] == "Abrir formulario"
    data = flow_data()
    # Primero lo que ya está en el pedido, con su precio, aunque se haya desactivado.
    assert (data["name1"], data["price1"], data["name2"]) == ("Roble 15 kg", "$6.000 por bolsa", "Pellet Sur 15 kg")
    assert data["quantities"] == {"q1": "3"}
    assert data["delivery"] == {"date": "2027-01-08", "window": "10:00-13:00"}
    assert {"id": "10:00-13:00", "title": "10:00 a 13:00"} in data["windows"] and len(data["windows"]) == 5
    assert data["fee"] == "Despacho: $0"


def test_una_fecha_que_ya_paso_queda_vacia(placed, clock):
    clock.return_value = NOW + timedelta(days=5)
    tap(placed, "correct")
    assert flow_data()["delivery"] == {"window": WINDOW}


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
    inbound = InboundMessage.objects.get(type="interactive")
    assert inbound.data["q1"] == "10" and inbound.order_form.used_at
    assert OutgoingMessage.objects.count() == 2  # El formulario y el resumen.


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
    assert InboundMessage.objects.get(type="interactive").customer == customer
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
    answer(**{**NEW, "name": "  ", "commune": "VILCUN"})
    assert not Customer.objects.exists() and not Order.objects.exists()
    assert "Revisa tu nombre. Elige Temuco o Padre Las Casas." in last().text
    assert flow_data()["customer"] == {"address": "Los Aromos 45"}
    assert flow_data()["quantities"] == {"q1": "10"}


def test_evento_repetido(customer, pellet):
    write()
    answer(wamid="wamid.x")
    answer(wamid="wamid.x")
    assert Order.objects.count() == 1
    assert OutgoingMessage.objects.filter(kind=K.ORDER_SUMMARY).count() == 1


def test_formulario_usado_dos_veces(placed):
    answer(OrderForm.objects.first())
    assert Order.objects.count() == 1
    assert last().kind == K.ORDER_FORM and last().text.startswith("Ya recibimos ese formulario. Si quieres")
    answer()  # El nuevo sí sirve.
    assert Order.objects.count() == 2


def test_formulario_vencido(customer, pellet, clock):
    write()
    clock.return_value = NOW + timedelta(days=5)
    answer(date="2027-01-15")
    assert not Order.objects.exists()
    assert last().kind == K.ORDER_FORM and "venció" in last().text


@pytest.mark.parametrize("case", ["token", "sin token", "otro número"])
def test_formulario_desconocido_o_de_otro_numero(customer, pellet, case):
    write()
    fields = {"token": "11111111-1111-1111-1111-111111111111" if case == "token" else "x"}
    answer(**({} if case == "otro número" else fields), phone="+56911112222" if case == "otro número" else PHONE)
    assert not Order.objects.exists()
    assert last().kind == K.ORDER_REPLY and LINK in last().text
    assert OrderForm.objects.get().used_at is None


@pytest.mark.parametrize(
    ("fields", "problem", "kept"),
    [
        ({"q1": ""}, "No indicaste cuántas bolsas quieres.", {}),
        ({"q1": "0"}, "No indicaste cuántas bolsas quieres.", {}),
        ({"q1": "2.5"}, "Las bolsas deben ser un número entero, hasta 999 por producto.", {}),
        ({"q1": "-3"}, "Las bolsas deben ser", {}),
        ({"q1": "1000", "q2": "4"}, "Las bolsas deben ser", {"q2": "4"}),
        ({"date": "2027-01-04"}, "La fecha de entrega ya no está disponible.", {"q1": "10"}),
        ({"date": "2027-02-04"}, "La fecha de entrega ya no está disponible.", {"q1": "10"}),
        ({"window": "10:00-13:00"}, "Falta elegir un horario de entrega.", {"q1": "10"}),
    ],
)
def test_datos_que_no_valen(customer, pellet, oak, fields, problem, kept):
    write()
    answer(**fields)
    assert not Order.objects.exists()
    assert last().kind == K.ORDER_FORM
    assert last().text.startswith("No registramos el pedido. ") and problem in last().text
    data = flow_data()
    assert data["quantities"] == kept
    assert ("date" in data["delivery"], "window" in data["delivery"]) == ("date" not in fields, "window" not in fields)


def test_un_numero_tambien_vale_como_bolsas(customer, pellet):
    write()
    answer(q1=12.0)
    assert Order.objects.get().lines.get().quantity == 12


def test_producto_desactivado_entretanto(customer, pellet, oak):
    write()
    Product.objects.filter(pk=pellet.pk).update(is_active=False)
    answer(q2="4")
    assert not Order.objects.exists()
    assert "Pellet Sur 15 kg ya no está disponible." in last().text
    assert (flow_data()["name1"], flow_data()["quantities"]) == ("Roble 15 kg", {"q1": "4"})


def test_cuarto_pedido_pendiente(customer, pellet):
    write()
    for _ in range(3):
        answer()
        order_forms.queue_form(PHONE, customer, "x")
    answer()
    assert Order.objects.count() == 3
    assert last().kind == K.ORDER_REPLY and "3 pedidos por confirmar" in last().text


def test_precio_que_cambio_con_el_formulario_abierto(customer, pellet):
    write()
    Product.objects.update(unit_price=5000)
    answer()
    order = Order.objects.with_totals().get()
    assert order.total == 52000 and "Total: $52.000" in last().text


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
    answer(q1="", q2="5", date="2027-01-09")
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
    answer(q1="")
    placed.refresh_from_db()
    assert placed.version == 1
    assert last().text.startswith("No registramos el cambio.") and OrderForm.objects.last().order == placed


@pytest.mark.parametrize("status", [S.CONFIRMED, S.CANCELLED])
def test_confirmado_o_cancelado_mientras_corregia(placed, status):
    tap(placed, "correct")
    services.transition(placed.pk, status)
    answer(q1="50")
    placed.refresh_from_db()
    assert placed.lines.get().quantity == 10
    assert last().kind == K.ORDER_REPLY and LINK in last().text


def test_modificado_mientras_corregia(placed, pellet):
    tap(placed, "correct")
    services.update_order(placed.pk, {"lines": [{"product": pellet, "quantity": 7}]})
    answer(q1="50")
    assert placed.lines.get().quantity == 7
    assert last().text.startswith("Tu pedido cambió") and "7 bolsas" in last().text


def test_correccion_usada_dos_veces_reenvia_el_resumen(placed):
    tap(placed, "correct")
    form = OrderForm.objects.last()
    answer(form, q1="12")
    answer(form, q1="50")
    assert placed.lines.get().quantity == 12
    assert last().kind == K.ORDER_SUMMARY and last().text.startswith("Ese formulario ya no vale.")


def test_un_pedido_con_mas_de_diez_productos_no_se_corrige_aqui(placed, make_product):
    services.update_order(placed.pk, {"lines": [{"product": make_product(), "quantity": 1} for _ in range(11)]})
    placed.refresh_from_db()
    tap(placed, "correct")
    assert last().kind == K.ORDER_REPLY and LINK in last().text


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
    assert [call[1] for call in sender.calls] == ["flow", "button"]
    assert sending.run_once(sender) == 0  # La confirmación espera el reintento del resumen.
    OutgoingMessage.objects.filter(status=D.PENDING).update(next_attempt_at=NOW - timedelta(seconds=1))
    sending.run_once(sender)
    sending.run_once(sender)
    assert [call[1] for call in sender.calls[2:]] == ["button", "pedido_confirmado"]


def test_si_meta_rechaza_el_formulario_sale_el_texto_una_vez(customer, pellet):
    write()
    blocked = SendResult(error_code="132068", reason="Meta bloqueó el formulario de pedido.")
    sending.run_once(RecordingSender(blocked))
    form, text = OutgoingMessage.objects.order_by("id")
    assert (form.status, text.kind, text.interactive) == (D.FAILED, K.AUTO_REPLY, None)
    assert text.text.endswith(LINK) and "toca el botón" not in text.text
    sending.run_once(RecordingSender(blocked))
    assert OutgoingMessage.objects.count() == 2


def test_rechazo_de_un_formulario_de_correccion(placed):
    sending.run_once(RecordingSender())
    tap(placed, "correct")
    sending.run_once(RecordingSender(SendResult(error_code="139000", reason="x")))
    assert last().text == f"No pudimos enviarte el formulario. Escríbenos aquí y te ayudamos: {LINK}"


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

    with pytest.raises(CommandError, match="No hay un formulario"):
        simulate("form", "9 1234 5678")
    simulate("message", "9 1234 5678", "Hola")
    simulate("form", "9 1234 5678", "--bags", "10", "--name", "Luis Soto", "--notices")
    order = Order.objects.get()
    assert (order.customer.name, order.lines.get().quantity) == ("Luis Soto", 10)
    simulate("tap", "9 1234 5678", "correct")
    simulate("form", "9 1234 5678", "--bags", "15")
    simulate("tap", "9 1234 5678", "accept")
    order.refresh_from_db()
    assert (order.lines.get().quantity, order.version, order.acceptance) == (15, 2, Acceptance.CURRENT)
