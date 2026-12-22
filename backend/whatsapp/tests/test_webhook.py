"""Webhook de WhatsApp: verificación, firma, estados, mensajes entrantes y
respuesta automática (tareas 4.1 a 4.3)."""

import json
import threading
from datetime import timedelta
from unittest import mock

import pytest
from django.db import connection
from django.test import Client
from django.utils import timezone

from orders.models import OrderStatus as S
from whatsapp import webhook
from whatsapp.models import (
    AutoReplyThrottle,
    DeliveryStatus as D,
    InboundMessage,
    MessageKind,
    OutgoingMessage,
    WhatsAppSettings,
)
from whatsapp.views import signature_for

URL = "/webhooks/whatsapp/"
SECRET = "secreto-de-la-app-de-prueba"
VERIFY = "token-de-verificacion-de-prueba"
ADMIN = "+56987654321"


@pytest.fixture(autouse=True)
def meta_settings(settings):
    settings.WHATSAPP_APP_SECRET = SECRET
    settings.WHATSAPP_VERIFY_TOKEN = VERIFY


@pytest.fixture
def contact(db):
    settings = WhatsAppSettings.load()
    settings.admin_phone = ADMIN
    settings.save()


def envelope(value: dict) -> dict:
    return {
        "object": "whatsapp_business_account",
        "entry": [{"id": "WABA", "changes": [{"field": "messages", "value": {"messaging_product": "whatsapp", **value}}]}],
    }


def status_event(wamid: str, status: str, **extra) -> dict:
    return envelope({"statuses": [{"id": wamid, "status": status, "timestamp": "1766500000", **extra}]})


def message_event(wamid="wamid.in.1", sender="56912345678", kind="text", **body) -> dict:
    message = {"from": sender, "id": wamid, "timestamp": "1766500000", "type": kind}
    message[kind] = body or ({"body": "Hola"} if kind == "text" else {"id": "media"})
    return envelope({"messages": [message]})


def post(payload, *, signature: str | None = "valid"):
    body = json.dumps(payload).encode()
    headers = {}
    if signature == "valid":
        headers["HTTP_X_HUB_SIGNATURE_256"] = signature_for(body, SECRET)
    elif signature is not None:
        headers["HTTP_X_HUB_SIGNATURE_256"] = signature
    return Client().post(URL, data=body, content_type="application/json", **headers)


@pytest.fixture
def sent_notice(make_order):
    order = make_order(status=S.CONFIRMED)
    message = OutgoingMessage.objects.get(order=order)
    OutgoingMessage.objects.filter(pk=message.pk).update(status=D.SENT, wamid="wamid.out.1", sent_at=timezone.now())
    message.refresh_from_db()
    return message


# --- Verificación y firma (4.1) ---------------------------------------------


@pytest.mark.django_db
def test_verificacion_con_el_token_correcto():
    response = Client().get(URL, {"hub.mode": "subscribe", "hub.verify_token": VERIFY, "hub.challenge": "1158201444"})
    assert response.status_code == 200
    assert response.content == b"1158201444"


@pytest.mark.django_db
@pytest.mark.parametrize("token", ["otro", ""])
def test_verificacion_con_otro_token(token):
    response = Client().get(URL, {"hub.mode": "subscribe", "hub.verify_token": token, "hub.challenge": "1158201444"})
    assert response.status_code == 403
    assert b"1158201444" not in response.content


@pytest.mark.django_db
def test_sin_token_configurado_no_se_verifica(settings):
    settings.WHATSAPP_VERIFY_TOKEN = ""
    response = Client().get(URL, {"hub.mode": "subscribe", "hub.verify_token": "", "hub.challenge": "1"})
    assert response.status_code == 403


@pytest.mark.django_db
@pytest.mark.parametrize("signature", [None, "sha256=deadbeef", "basura"])
def test_firma_ausente_o_invalida_se_rechaza_sin_cambios(sent_notice, contact, signature):
    response = post(status_event("wamid.out.1", "read"), signature=signature)
    assert response.status_code == 403
    response = post(message_event(), signature=signature)
    assert response.status_code == 403

    sent_notice.refresh_from_db()
    assert sent_notice.status == D.SENT
    assert not InboundMessage.objects.exists()
    assert not OutgoingMessage.objects.filter(kind=MessageKind.AUTO_REPLY).exists()


@pytest.mark.django_db
def test_firma_de_otro_cuerpo_se_rechaza(sent_notice):
    other = signature_for(json.dumps(status_event("wamid.out.1", "delivered")).encode(), SECRET)
    response = post(status_event("wamid.out.1", "read"), signature=other)
    assert response.status_code == 403


@pytest.mark.django_db
def test_sin_secreto_configurado_todo_se_rechaza(settings, sent_notice):
    settings.WHATSAPP_APP_SECRET = ""
    body = json.dumps(status_event("wamid.out.1", "read")).encode()
    response = Client().post(
        URL, data=body, content_type="application/json", HTTP_X_HUB_SIGNATURE_256=signature_for(body, "")
    )
    assert response.status_code == 403


@pytest.mark.django_db
def test_evento_firmado_que_no_interesa_responde_200():
    payload = {"object": "whatsapp_business_account", "entry": [{"changes": [{"field": "account_update", "value": {}}]}]}
    assert post(payload).status_code == 200


@pytest.mark.django_db
def test_no_acepta_otros_metodos():
    assert Client().put(URL).status_code == 405


# --- Estados de entrega (4.2) -------------------------------------------------


@pytest.mark.django_db
def test_aviso_leido(sent_notice):
    assert post(status_event("wamid.out.1", "read")).status_code == 200
    sent_notice.refresh_from_db()
    assert sent_notice.status == D.READ


@pytest.mark.django_db
def test_estados_desordenados_no_retroceden(sent_notice):
    post(status_event("wamid.out.1", "read"))
    post(status_event("wamid.out.1", "delivered"))
    post(status_event("wamid.out.1", "sent"))
    sent_notice.refresh_from_db()
    assert sent_notice.status == D.READ


@pytest.mark.django_db
def test_entregado_y_luego_leido(sent_notice):
    post(status_event("wamid.out.1", "delivered"))
    sent_notice.refresh_from_db()
    assert sent_notice.status == D.DELIVERED
    post(status_event("wamid.out.1", "read"))
    sent_notice.refresh_from_db()
    assert sent_notice.status == D.READ


@pytest.mark.django_db
def test_fallo_informado_despues_del_envio(sent_notice):
    errors = [{"code": 131026, "title": "Message undeliverable", "error_data": {"details": "x"}}]
    post(status_event("wamid.out.1", "failed", errors=errors))
    sent_notice.refresh_from_db()
    assert (sent_notice.status, sent_notice.error_code) == (D.FAILED, "131026")
    assert sent_notice.error_reason == "El celular no puede recibir mensajes de WhatsApp."


@pytest.mark.django_db
def test_un_fallo_no_pisa_una_entrega(sent_notice):
    post(status_event("wamid.out.1", "delivered"))
    post(status_event("wamid.out.1", "failed", errors=[{"code": 131000}]))
    sent_notice.refresh_from_db()
    assert sent_notice.status == D.DELIVERED


@pytest.mark.django_db
def test_estado_de_un_mensaje_desconocido_se_ignora():
    assert post(status_event("wamid.otro", "read")).status_code == 200


# --- Mensajes entrantes (4.2) ---------------------------------------------------


@pytest.mark.django_db
def test_mensaje_de_un_cliente_registrado(make_customer):
    customer = make_customer(phone="+56912345678")
    post(message_event(body="Hola, ¿tienen pellets?"))

    inbound = InboundMessage.objects.get()
    assert (inbound.phone, inbound.customer, inbound.type) == ("+56912345678", customer, "text")
    assert inbound.text == "Hola, ¿tienen pellets?"
    assert inbound.sent_at.timestamp() == 1766500000


@pytest.mark.django_db
def test_mensaje_sin_texto_de_un_numero_desconocido():
    post(message_event(kind="image", id="media.1"))
    post(message_event(wamid="wamid.in.2", kind="audio", id="media.2"))

    assert [(m.type, m.text, m.customer) for m in InboundMessage.objects.order_by("id")] == [
        ("image", "", None),
        ("audio", "", None),
    ]


@pytest.mark.django_db
def test_mismo_mensaje_entregado_dos_veces(contact):
    post(message_event())
    post(message_event())

    assert InboundMessage.objects.count() == 1
    assert OutgoingMessage.objects.filter(kind=MessageKind.AUTO_REPLY).count() == 1


# --- Respuesta automática (4.3) ---------------------------------------------------


@pytest.mark.django_db
def test_primer_mensaje_recibe_el_contacto(contact):
    post(message_event())

    reply = OutgoingMessage.objects.get(kind=MessageKind.AUTO_REPLY)
    assert (reply.phone, reply.status) == ("+56912345678", D.PENDING)
    assert reply.text == (
        "Hola, este número solo envía avisos automáticos de tus pedidos de pellets. "
        "Para hacer un pedido o cualquier consulta, escríbenos aquí: https://wa.me/56987654321"
    )


@pytest.mark.django_db
def test_no_se_repite_antes_de_24_horas_y_si_despues(contact):
    start = timezone.now()
    with mock.patch("django.utils.timezone.now", return_value=start):
        post(message_event(wamid="wamid.in.1"))
    with mock.patch("django.utils.timezone.now", return_value=start + timedelta(hours=2)):
        post(message_event(wamid="wamid.in.2"))
    assert OutgoingMessage.objects.filter(kind=MessageKind.AUTO_REPLY).count() == 1
    assert InboundMessage.objects.count() == 2

    with mock.patch("django.utils.timezone.now", return_value=start + timedelta(hours=24, seconds=1)):
        post(message_event(wamid="wamid.in.3"))
    assert OutgoingMessage.objects.filter(kind=MessageKind.AUTO_REPLY).count() == 2


@pytest.mark.django_db
def test_numeros_distintos_reciben_cada_uno_su_respuesta(contact):
    post(message_event(wamid="wamid.in.1", sender="56911111111"))
    post(message_event(wamid="wamid.in.2", sender="56922222222"))
    assert OutgoingMessage.objects.filter(kind=MessageKind.AUTO_REPLY).count() == 2


@pytest.mark.django_db
def test_sin_contacto_no_responde_y_guarda_el_mensaje():
    post(message_event())
    assert InboundMessage.objects.count() == 1
    assert not OutgoingMessage.objects.filter(kind=MessageKind.AUTO_REPLY).exists()
    assert not AutoReplyThrottle.objects.exists()


@pytest.mark.django_db
def test_una_reaccion_se_guarda_sin_respuesta(contact):
    # Meta envía la reacción como un mensaje; responderla sería molesto ("👍" a un aviso).
    post(message_event(kind="reaction", message_id="wamid.out.1", emoji="👍"))

    inbound = InboundMessage.objects.get()
    assert (inbound.type, inbound.text) == ("reaction", "👍")
    assert not OutgoingMessage.objects.filter(kind=MessageKind.AUTO_REPLY).exists()
    # Tampoco consume la respuesta del día: si después escribe, la recibe.
    assert not AutoReplyThrottle.objects.exists()
    post(message_event(wamid="wamid.in.2"))
    assert OutgoingMessage.objects.filter(kind=MessageKind.AUTO_REPLY).count() == 1


@pytest.mark.django_db(transaction=True)
def test_dos_mensajes_simultaneos_encolan_una_sola_respuesta(contact):
    barrier = threading.Barrier(2)
    errors: list = []

    def receive(wamid):
        try:
            barrier.wait(5)
            webhook.receive_message(
                {"from": "56912345678", "id": wamid, "timestamp": "1766500000", "type": "text", "text": {"body": "x"}}
            )
        except Exception as error:  # pragma: no cover - se reporta abajo
            errors.append(error)
        finally:
            connection.close()

    threads = [threading.Thread(target=receive, args=(f"wamid.in.{i}",)) for i in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert errors == []
    assert InboundMessage.objects.count() == 2
    assert OutgoingMessage.objects.filter(kind=MessageKind.AUTO_REPLY).count() == 1
