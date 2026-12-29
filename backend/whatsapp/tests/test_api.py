"""Endpoints del contacto y de los avisos del pedido (tarea 5.1)."""

import pytest
from django.utils import timezone

from orders import services as order_services
from orders.models import OrderStatus as S
from whatsapp.models import DeliveryStatus as D, OutgoingMessage, WhatsAppSettings

CONTACT = "/api/settings/whatsapp-contact/"
TOKEN = "token-que-no-debe-aparecer"


def notices(order_id: int) -> str:
    return f"/api/orders/{order_id}/notifications/"


@pytest.fixture(autouse=True)
def secrets(settings):
    settings.WHATSAPP_ACCESS_TOKEN = TOKEN
    settings.WHATSAPP_APP_SECRET = TOKEN
    settings.WHATSAPP_VERIFY_TOKEN = TOKEN


def test_contacto_vacio_por_defecto(api):
    response = api.get(CONTACT)
    assert response.status_code == 200
    assert response.json()["admin_phone"] == ""


def test_guardar_el_contacto_lo_normaliza(api):
    response = api.put(CONTACT, {"admin_phone": "9 1234 5678"}, format="json")

    assert response.status_code == 200
    assert response.json()["admin_phone"] == "+56912345678"
    assert WhatsAppSettings.load().admin_phone == "+56912345678"


def test_un_telefono_fijo_se_rechaza(api):
    response = api.put(CONTACT, {"admin_phone": "45 221 3344"}, format="json")

    assert response.status_code == 400
    assert response.json()["admin_phone"] == ["El celular no es válido. Escribe un celular chileno, por ejemplo 9 1234 5678."]
    assert WhatsAppSettings.load().admin_phone == ""


def test_guardar_vacio_desactiva_la_respuesta(api):
    api.put(CONTACT, {"admin_phone": "912345678"}, format="json")
    response = api.put(CONTACT, {"admin_phone": "  "}, format="json")

    assert response.status_code == 200
    assert WhatsAppSettings.load().admin_phone == ""


def test_avisos_del_pedido_del_mas_reciente_al_mas_antiguo(api, make_order):
    order = make_order(status=S.CONFIRMED)
    order_services.transition(order.pk, S.OUT_FOR_DELIVERY)
    confirm = OutgoingMessage.objects.get(order=order, template="pedido_confirmado")
    OutgoingMessage.objects.filter(pk=confirm.pk).update(
        status=D.FAILED, error_reason="El celular no puede recibir mensajes de WhatsApp."
    )
    reparto = OutgoingMessage.objects.get(order=order, template="pedido_en_reparto")
    OutgoingMessage.objects.filter(pk=reparto.pk).update(status=D.SENDING)

    response = api.get(notices(order.pk))

    assert response.status_code == 200
    body = response.json()
    assert [(n["to_status"], n["status"]) for n in body] == [
        ("OUT_FOR_DELIVERY", "PENDING"),  # SENDING se muestra como pendiente
        ("CONFIRMED", "FAILED"),
    ]
    assert body[1]["error_reason"] == "El celular no puede recibir mensajes de WhatsApp."
    assert set(body[0]) == {"id", "kind", "version", "to_status", "template", "status", "error_reason", "simulated", "created_at", "sent_at"}


def test_aviso_simulado_se_indica(api, make_order):
    order = make_order(status=S.CONFIRMED)
    OutgoingMessage.objects.filter(order=order).update(status=D.SENT, simulated=True, sent_at=timezone.now(), wamid="fake.1")

    assert api.get(notices(order.pk)).json()[0]["simulated"] is True


def test_pedido_sin_avisos(api, make_order):
    assert api.get(notices(make_order().pk)).json() == []


def test_pedido_inexistente(api):
    assert api.get(notices(999999)).status_code == 404


def test_sin_sesion_se_rechaza(anon_api, make_order):
    order = make_order()
    assert anon_api.get(notices(order.pk)).status_code == 401
    assert anon_api.get(CONTACT).status_code == 401
    assert anon_api.put(CONTACT, {"admin_phone": "912345678"}, format="json").status_code == 401


def test_sin_autorizacion_se_rechaza(forbidden_api, make_order):
    assert forbidden_api.get(notices(make_order().pk)).status_code == 403
    assert forbidden_api.get(CONTACT).status_code == 403


def test_las_respuestas_no_incluyen_credenciales(api, make_order):
    order = make_order(status=S.CONFIRMED)
    for response in (api.get(notices(order.pk)), api.get(CONTACT), api.put(CONTACT, {"admin_phone": "x"}, format="json")):
        assert TOKEN not in response.content.decode()
