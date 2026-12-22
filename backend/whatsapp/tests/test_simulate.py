"""Comando whatsapp_simulate contra un servidor de prueba (tarea 4.4)."""

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from orders.models import OrderStatus as S
from whatsapp import sending
from whatsapp.models import DeliveryStatus as D, InboundMessage, MessageKind, OutgoingMessage, WhatsAppSettings

SECRET = "secreto-local"


@pytest.fixture
def webhook_url(live_server, settings):
    settings.WHATSAPP_APP_SECRET = SECRET
    settings.WHATSAPP_SENDER = "fake"
    return f"{live_server.url}/webhooks/whatsapp/"


@pytest.mark.django_db(transaction=True)
def test_simular_leido_sobre_un_aviso_enviado(make_order, webhook_url):
    order = make_order(status=S.CONFIRMED)
    sending.run_once()

    call_command("whatsapp_simulate", "--url", webhook_url, "status", f"#{order.pk}", "read")

    assert OutgoingMessage.objects.get(order=order).status == D.READ


@pytest.mark.django_db(transaction=True)
def test_simular_un_fallo_con_su_codigo(make_order, webhook_url):
    order = make_order(status=S.CONFIRMED)
    sending.run_once()
    wamid = OutgoingMessage.objects.get(order=order).wamid

    call_command("whatsapp_simulate", "--url", webhook_url, "status", wamid, "failed", "--code", "132001")

    message = OutgoingMessage.objects.get(order=order)
    assert (message.status, message.error_code) == (D.FAILED, "132001")


@pytest.mark.django_db(transaction=True)
def test_simular_un_mensaje_encola_la_respuesta(webhook_url):
    settings = WhatsAppSettings.load()
    settings.admin_phone = "+56987654321"
    settings.save()

    call_command("whatsapp_simulate", "--url", webhook_url, "message", "9 1111 2222", "Hola")

    assert InboundMessage.objects.get().phone == "+56911112222"
    reply = OutgoingMessage.objects.get(kind=MessageKind.AUTO_REPLY)
    sending.run_once()
    reply.refresh_from_db()
    assert reply.status == D.SENT and reply.simulated


def test_sin_secreto_termina_con_un_mensaje_claro(settings):
    settings.WHATSAPP_APP_SECRET = ""
    with pytest.raises(CommandError, match="Falta WHATSAPP_APP_SECRET"):
        call_command("whatsapp_simulate", "message", "9 1111 2222", "Hola")


@pytest.mark.django_db
def test_pedido_sin_avisos_enviados(settings, make_order):
    settings.WHATSAPP_APP_SECRET = SECRET
    order = make_order()
    with pytest.raises(CommandError, match="no tiene avisos enviados"):
        call_command("whatsapp_simulate", "status", f"#{order.pk}", "read")
