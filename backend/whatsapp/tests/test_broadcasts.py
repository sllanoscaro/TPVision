"""Envíos masivos: destinatarios, vista previa, envío, revisión previa y resultado."""

import threading
from datetime import UTC, datetime, timedelta

import pytest
from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from customers.consent import set_shipment_notices
from customers.models import ConsentSource, ShipmentNotices as N
from inventory.models import Shipment, ShipmentLine
from inventory.services import void_shipment
from orders import services as order_services
from orders.models import Order, OrderStatus as S
from whatsapp import audience, broadcasts, sending
from whatsapp.audience import Filters
from whatsapp.cloud_api import SendResult
from whatsapp.models import Broadcast, BroadcastKind as K, DeliveryStatus as D, MessageKind, OutgoingMessage

from .test_sending import RecordingSender

URL = "/api/whatsapp/broadcasts/"
PREVIEW = f"{URL}preview/"


@pytest.fixture
def subscriber(make_customer):
    def _make(status=N.GRANTED, **fields):
        customer = make_customer(**fields)
        if status != N.UNSET:
            set_shipment_notices(customer, status, ConsentSource.ADMIN)
        return customer

    return _make


@pytest.fixture
def make_shipment(make_product):
    def _make(*products):
        shipment = Shipment.objects.create(arrival_date=timezone.localdate())
        for product in products or (make_product(brand="Pellet Sur"),):
            ShipmentLine.objects.create(shipment=shipment, product=product, quantity=40)
        return shipment

    return _make


@pytest.fixture
def order_for(make_product):
    def _make(customer, product=None, created_at=None, cancelled=False):
        order = order_services.create_order(
            customer=customer, lines=[{"product": product or make_product(), "quantity": 1}], delivery_fee=0
        )
        if cancelled:
            order_services.transition(order.pk, S.CANCELLED)
        if created_at:
            Order.objects.filter(pk=order.pk).update(created_at=created_at)
        return order

    return _make


def recipients(filters=Filters(), kind=K.SHIPMENT, shipment=None):
    return [c.name for c in audience.eligible(audience.filtered(filters), kind, shipment)]


def send(shipment, *customers, kind=K.SHIPMENT):
    return broadcasts.create(kind, shipment, Filters(), [c.pk for c in customers])


# --- Modelos -----------------------------------------------------------------


@pytest.mark.django_db
def test_la_base_rechaza_combinaciones_invalidas(make_shipment, make_customer):
    shipment, customer = make_shipment(), make_customer()
    invitation = Broadcast.objects.create(kind=K.INVITATION)
    invalid = [
        lambda: Broadcast.objects.create(kind=K.SHIPMENT),
        lambda: Broadcast.objects.create(kind=K.INVITATION, shipment=shipment),
        lambda: OutgoingMessage.objects.create(kind=MessageKind.SHIPMENT_NOTICE, customer=customer, template="x"),
        lambda: OutgoingMessage.objects.create(kind=MessageKind.INVITATION, customer=customer, broadcast=invitation),
        lambda: OutgoingMessage.objects.create(kind=MessageKind.CONSENT_REPLY, text="Listo"),
    ]
    for create in invalid:
        with pytest.raises(IntegrityError), transaction.atomic():
            create()


# --- Destinatarios -------------------------------------------------------------


@pytest.mark.django_db
def test_segun_el_consentimiento_y_si_esta_activo(subscriber, make_shipment):
    subscriber(name="Acepta")
    subscriber(name="Baja", status=N.WITHDRAWN)
    subscriber(name="Nada", status=N.UNSET)
    subscriber(name="Inactivo", is_active=False)
    subscriber(name="Inactivo sin respuesta", status=N.UNSET, is_active=False)
    shipment = make_shipment()

    assert recipients(shipment=shipment) == ["Acepta"]
    assert recipients(kind=K.INVITATION) == ["Nada"]
    assert audience.excluded(audience.filtered(Filters()), K.SHIPMENT, shipment) == {"WITHDRAWN": 1, "UNSET": 1}
    assert audience.excluded(audience.filtered(Filters()), K.INVITATION, None) == {"WITHDRAWN": 1, "GRANTED": 1}


@pytest.mark.django_db
def test_filtros_por_comuna_y_producto(subscriber, make_product, make_shipment, order_for):
    sur, norte = make_product(), make_product()
    ana = subscriber(name="Ana")
    luis = subscriber(name="Luis", commune="PLC")
    cancelado = subscriber(name="Cancelado")
    order_for(ana, sur)
    order_for(ana, sur)
    order_for(luis, sur)
    order_for(cancelado, sur, cancelled=True)
    order_for(cancelado, norte)
    shipment = make_shipment()

    assert recipients(Filters(commune="PLC"), shipment=shipment) == ["Luis"]
    assert recipients(Filters(product=sur.pk), shipment=shipment) == ["Ana", "Luis"]
    assert recipients(Filters(product=sur.pk, commune="TEMUCO"), shipment=shipment) == ["Ana"]
    assert recipients(Filters(product=norte.pk), shipment=shipment) == ["Cancelado"]


@pytest.mark.django_db
def test_filtro_por_el_ultimo_pedido_en_hora_de_chile(subscriber, make_shipment, order_for):
    # 02:30 UTC del 11 de julio son las 22:30 del 10 en Chile.
    ana, luis = subscriber(name="Ana"), subscriber(name="Luis")
    subscriber(name="Sin pedidos")
    order_for(ana, created_at=datetime(2026, 7, 11, 2, 30, tzinfo=UTC))
    order_for(ana, created_at=datetime(2026, 8, 20, 15, tzinfo=UTC), cancelled=True)
    order_for(luis, created_at=datetime(2026, 7, 5, 15, tzinfo=UTC))
    order_for(luis, created_at=datetime(2026, 9, 1, 15, tzinfo=UTC))
    shipment = make_shipment()
    july_10, july_11 = datetime(2026, 7, 10).date(), datetime(2026, 7, 11).date()

    assert recipients(Filters(last_order_to=july_10), shipment=shipment) == ["Ana"]
    assert recipients(Filters(last_order_from=july_10, last_order_to=july_10), shipment=shipment) == ["Ana"]
    # Cuenta el último pedido, no cualquiera.
    assert recipients(Filters(last_order_from=july_11), shipment=shipment) == ["Luis"]


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("status", "code", "hours", "again", "reason"),
    [
        (D.PENDING, "", 0, False, "ALREADY_SENT"),
        (D.SENT, "", 0, False, "ALREADY_SENT"),
        (D.READ, "", 0, False, "ALREADY_SENT"),
        (D.FAILED, "132001", 0, True, None),
        (D.FAILED, "interrupted", 48, False, "ALREADY_SENT"),
        (D.FAILED, "131049", 23, False, "LIMITED"),
        (D.FAILED, "131049", 25, True, None),
    ],
)
def test_mensajes_previos(subscriber, make_product, make_shipment, status, code, hours, again, reason):
    ana, shipment = subscriber(name="Ana"), make_shipment()
    send(shipment, ana)
    OutgoingMessage.objects.update(
        status=status, error_code=code, updated_at=timezone.now() - timedelta(hours=hours)
    )

    assert recipients(shipment=shipment) == (["Ana"] if again else [])
    assert audience.excluded(audience.filtered(Filters()), K.SHIPMENT, shipment) == ({reason: 1} if reason else {})
    # Otro cargamento no se ve afectado.
    assert recipients(shipment=make_shipment(make_product())) == ["Ana"]


# --- Texto y creación ------------------------------------------------------------


@pytest.mark.django_db
def test_texto_con_los_productos_sin_precios_ni_cantidades(make_product, make_shipment):
    a, b, c = (make_product(brand=brand, unit_price=4990) for brand in ("Sur", "Andes", "Lago"))

    assert "pellets: Sur 15 kg. Si" in broadcasts.preview_text(K.SHIPMENT, make_shipment(a))
    assert "pellets: Sur 15 kg y Andes 15 kg. Si" in broadcasts.preview_text(K.SHIPMENT, make_shipment(a, b))
    text = broadcasts.preview_text(K.SHIPMENT, make_shipment(a, b, c), "Ana {x}")
    assert text.startswith("Hola Ana {x}!") and "Sur 15 kg, Andes 15 kg y Lago 15 kg" in text
    assert "4990" not in text and "40" not in text


@pytest.mark.django_db
def test_crear_revisa_otra_vez_a_cada_cliente(subscriber, make_shipment):
    ana, luis, shipment = subscriber(name="Ana"), subscriber(name="Luis"), make_shipment()
    set_shipment_notices(luis, N.WITHDRAWN, ConsentSource.WHATSAPP_BUTTON)

    broadcast = send(shipment, ana, luis)

    message = broadcast.messages.get()
    assert (message.customer, message.template) == (ana, "cargamento_disponible")
    assert message.params == {"nombre": "Ana", "productos": "Pellet Sur 15 kg"}
    with pytest.raises(broadcasts.BroadcastConflict) as conflict:
        send(shipment, ana, luis)
    assert conflict.value.code == "no_recipients"
    assert Broadcast.objects.count() == 1


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("kind", [K.SHIPMENT, K.INVITATION])
def test_dos_confirmaciones_simultaneas_dan_un_solo_mensaje(subscriber, make_shipment, kind):
    customer = subscriber(status=N.GRANTED if kind == K.SHIPMENT else N.UNSET)
    shipment = make_shipment() if kind == K.SHIPMENT else None
    started, codes = threading.Event(), []

    def other():
        try:
            started.wait(5)
            send(shipment, customer, kind=kind)
        except broadcasts.BroadcastConflict as conflict:
            codes.append(conflict.code)
        finally:
            connection.close()

    thread = threading.Thread(target=other)
    thread.start()
    with transaction.atomic():
        send(shipment, customer, kind=kind)
        started.set()
        thread.join(0.3)
        assert thread.is_alive()
    thread.join(5)

    assert codes == ["no_recipients"]
    assert OutgoingMessage.objects.count() == 1


# --- Envío -----------------------------------------------------------------------


@pytest.mark.django_db
def test_se_envia_al_celular_vigente(subscriber, make_shipment):
    ana = subscriber()
    send(make_shipment(), ana)
    type(ana).objects.filter(pk=ana.pk).update(phone="+56911112222")
    sender = RecordingSender()

    sending.run_once(sender)

    assert sender.calls == [("+56911112222", "cargamento_disponible")]
    assert OutgoingMessage.objects.get().status == D.SENT


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("change", "code", "reason"),
    [
        (lambda c, s: set_shipment_notices(c, N.WITHDRAWN, ConsentSource.WHATSAPP_BUTTON), "not_eligible", "dejó de aceptar"),
        (lambda c, s: type(c).objects.filter(pk=c.pk).update(is_active=False), "not_eligible", "desactivado"),
        (lambda c, s: c.delete(), "not_eligible", "eliminado"),
        (lambda c, s: void_shipment(s.pk), "shipment_voided", "se anuló"),
    ],
)
def test_no_sale_si_dejo_de_corresponder(subscriber, make_shipment, change, code, reason):
    customer, shipment = subscriber(), make_shipment()
    broadcast = send(shipment, customer)
    change(customer, shipment)
    sender = RecordingSender()

    sending.run_once(sender)

    message = broadcast.messages.get()
    assert sender.calls == []
    assert (message.status, message.error_code) == (D.FAILED, code)
    assert reason in message.error_reason


@pytest.mark.django_db
def test_invitacion_a_quien_ya_respondio_no_sale(subscriber):
    customer = subscriber(status=N.UNSET)
    send(None, customer, kind=K.INVITATION)
    set_shipment_notices(customer, N.GRANTED, ConsentSource.ADMIN)
    sender = RecordingSender()

    sending.run_once(sender)

    assert sender.calls == []


@pytest.mark.django_db
def test_marketing_detenido_al_enviar_da_de_baja(subscriber, make_shipment):
    customer = subscriber()
    send(make_shipment(), customer)

    sending.run_once(RecordingSender(SendResult(error_code="131050", reason="Dejó de aceptar.")))

    customer.refresh_from_db()
    assert (customer.shipment_notices, customer.shipment_notices_source) == (N.WITHDRAWN, "WHATSAPP_SETTINGS")
    assert OutgoingMessage.objects.get().status == D.FAILED


# --- API -------------------------------------------------------------------------


def test_vista_previa_y_envio(api, subscriber, make_shipment):
    ana, luis = subscriber(name="Ana"), subscriber(name="Luis", commune="PLC")
    subscriber(name="Nada", status=N.UNSET)
    shipment = make_shipment()
    target = {"kind": "SHIPMENT", "shipment": shipment.pk}

    body = api.get(PREVIEW, target).json()
    assert body["text"].startswith("Hola Ana!, nos llegó")
    assert body["button"] == "No recibir más avisos"
    assert body["recipients"] == [
        {"id": ana.pk, "name": "Ana", "commune": "TEMUCO"},
        {"id": luis.pk, "name": "Luis", "commune": "PLC"},
    ]
    assert body["excluded"] == {"UNSET": 1}
    assert [r["name"] for r in api.get(PREVIEW, {**target, "commune": "PLC"}).json()["recipients"]] == ["Luis"]

    set_shipment_notices(luis, N.WITHDRAWN, ConsentSource.WHATSAPP_BUTTON)
    data = {**target, "commune": "TEMUCO", "customers": [ana.pk, luis.pk]}
    response = api.post(URL, data, format="json")
    assert response.status_code == 201
    assert (response.json()["created"], response.json()["skipped"]) == (1, 1)
    assert Broadcast.objects.get().filters == {"commune": "TEMUCO"}

    repeated = api.post(URL, data, format="json")
    assert (repeated.status_code, repeated.json()["code"]) == (409, "no_recipients")


def test_datos_invalidos(api, subscriber, make_shipment):
    customer, shipment = subscriber(), make_shipment()
    base = {"kind": "SHIPMENT", "shipment": shipment.pk}

    assert "shipment" in api.get(PREVIEW, {"kind": "SHIPMENT"}).json()
    assert api.get(PREVIEW, {"kind": "SHIPMENT", "shipment": 999999}).status_code == 400
    assert api.get(PREVIEW, {"kind": "OTRO"}).status_code == 400
    dates = {"last_order_from": "2026-12-10", "last_order_to": "2026-12-01"}
    assert "last_order_to" in api.get(PREVIEW, {**base, **dates}).json()
    assert api.post(URL, {**base, "customers": []}, format="json").status_code == 400

    void_shipment(shipment.pk)
    assert api.get(PREVIEW, base).json()["code"] == "shipment_voided"
    voided = api.post(URL, {**base, "customers": [customer.pk]}, format="json")
    assert (voided.status_code, voided.json()["code"]) == (409, "shipment_voided")
    assert api.get(URL, base).status_code == 200


def test_resultado_con_fallos(api, subscriber, make_shipment):
    customers = [subscriber(name=f"Cliente {i:02}") for i in range(12)]
    shipment = make_shipment()
    messages = list(send(shipment, *customers).messages.order_by("customer__name"))
    for index, message in enumerate(messages):
        message.status = D.DELIVERED if index < 5 else D.READ if index < 9 else D.SENT if index == 9 else D.FAILED
        message.error_reason = "Meta no entregó el mensaje." if index > 9 else ""
        message.save()
    customers[11].delete()

    body = api.get(URL, {"kind": "SHIPMENT", "shipment": shipment.pk}).json()

    assert body["shipment"]["id"] == shipment.pk and body["shipment"]["has_notices"] is True
    result = body["results"][0]
    assert (result["total"], result["reached"], result["on_the_way"], result["failed"]) == (12, 9, 1, 2)
    assert [(f["name"], f["reason"]) for f in result["failures"]] == [
        ("Cliente 10", "Meta no entregó el mensaje."),
        ("Cliente eliminado", "Meta no entregó el mensaje."),
    ]
    assert api.get(URL, {"kind": "INVITATION"}).json() == {"shipment": None, "results": []}


def test_exige_sesion(anon_api, forbidden_api):
    for client in (anon_api, forbidden_api):
        for response in (
            client.get(PREVIEW, {"kind": "INVITATION"}),
            client.get(URL, {"kind": "INVITATION"}),
            client.post(URL, {"kind": "INVITATION", "customers": [1]}, format="json"),
        ):
            assert response.status_code in (401, 403)
