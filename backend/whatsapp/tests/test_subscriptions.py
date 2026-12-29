"""Suscripción y baja con los botones de WhatsApp."""

import pytest
from django.core.management import CommandError, call_command
from django.utils import timezone

from customers.consent import set_shipment_notices
from customers.models import ConsentSource, ShipmentNotices as N
from whatsapp import broadcasts, sending, webhook
from whatsapp.audience import Filters
from whatsapp.models import (
    AutoReplyThrottle,
    BroadcastKind as K,
    DeliveryStatus as D,
    InboundMessage,
    MessageKind,
    OutgoingMessage,
)

from .test_sending import RecordingSender
from .test_simulate import webhook_url  # noqa: F401
from .test_webhook import contact, envelope, message_event, status_event  # noqa: F401

STOP, JOIN = "No recibir más avisos", "Quiero recibir avisos"


def tap(customer, label, *, context=None, wamid="wamid.tap.1", at=None):
    message = {
        "from": customer.phone.removeprefix("+"),
        "id": wamid,
        "timestamp": str(int((at or timezone.now()).timestamp())),
        "type": "button",
        "button": {"payload": label, "text": label},
    }
    if context:
        message["context"] = {"id": context}
    webhook.process(envelope({"messages": [message]}))


@pytest.fixture
def invited(make_customer):
    customer = make_customer()
    broadcasts.create(K.INVITATION, None, Filters(), [customer.pk])
    sending.run_once(RecordingSender())
    return customer


def state(customer):
    customer.refresh_from_db()
    return customer.shipment_notices


def replies():
    return list(OutgoingMessage.objects.filter(kind=MessageKind.CONSENT_REPLY).values_list("text", flat=True))


@pytest.mark.django_db
def test_aceptar_la_invitacion(invited, contact):  # noqa: F811
    # Se reconoce por el mensaje tocado, aunque el texto del botón haya cambiado en Meta.
    tap(invited, "Otro texto", context="wamid.1")

    assert state(invited) == N.GRANTED
    assert invited.shipment_notices_source == ConsentSource.WHATSAPP_BUTTON
    assert len(replies()) == 1 and replies()[0].startswith("Listo, te avisaremos")
    assert InboundMessage.objects.get().text == "Otro texto"
    assert not OutgoingMessage.objects.filter(kind=MessageKind.AUTO_REPLY).exists()
    assert not AutoReplyThrottle.objects.exists()


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("label", "before", "after"),
    [(STOP, N.GRANTED, N.WITHDRAWN), (JOIN, N.WITHDRAWN, N.GRANTED), (f"{JOIN} de cargamento", N.UNSET, N.GRANTED)],
)
def test_por_el_texto_si_no_se_conoce_el_mensaje(make_customer, label, before, after):
    customer = make_customer()
    if before != N.UNSET:
        set_shipment_notices(customer, before, ConsentSource.ADMIN)

    tap(customer, label, context="wamid.desconocido")

    assert state(customer) == after


@pytest.mark.django_db
def test_repetido_segundo_toque_y_toque_atrasado(make_customer):
    customer = make_customer()
    now = timezone.now()
    set_shipment_notices(customer, N.GRANTED, ConsentSource.ADMIN, now - timezone.timedelta(days=1))

    tap(customer, STOP)
    tap(customer, STOP)  # El mismo evento, entregado otra vez.
    tap(customer, STOP, wamid="wamid.tap.2")
    tap(customer, JOIN, wamid="wamid.tap.3", at=now - timezone.timedelta(hours=2))

    assert state(customer) == N.WITHDRAWN
    assert len(replies()) == 1
    assert InboundMessage.objects.count() == 3


@pytest.mark.django_db
def test_celular_sin_cliente(invited, contact):  # noqa: F811
    phone = invited.phone
    type(invited).objects.filter(pk=invited.pk).update(phone="+56911110000")
    invited.phone = phone

    tap(invited, JOIN, context="wamid.1")

    assert state(invited) == N.UNSET
    assert InboundMessage.objects.get().customer is None
    assert replies() == []


@pytest.mark.django_db
def test_baja_y_luego_una_consulta(make_customer, contact):  # noqa: F811
    customer = make_customer()
    set_shipment_notices(customer, N.GRANTED, ConsentSource.ADMIN)

    tap(customer, STOP)
    webhook.process(message_event(sender=customer.phone.removeprefix("+")))

    kinds = list(OutgoingMessage.objects.order_by("id").values_list("kind", flat=True))
    assert kinds == [MessageKind.CONSENT_REPLY, MessageKind.AUTO_REPLY]


@pytest.mark.django_db
def test_un_boton_desconocido_es_un_mensaje_cualquiera(make_customer, contact):  # noqa: F811
    customer = make_customer()

    tap(customer, "Otra cosa")

    assert state(customer) == N.UNSET
    assert OutgoingMessage.objects.get().kind == MessageKind.AUTO_REPLY


@pytest.mark.django_db
@pytest.mark.parametrize(("code", "after"), [(131050, N.WITHDRAWN), (131049, N.UNSET)])
def test_fallo_informado_por_el_webhook(invited, code, after):
    webhook.process(status_event("wamid.1", "failed", errors=[{"code": code}]))

    assert OutgoingMessage.objects.get().status == D.FAILED
    assert state(invited) == after
    assert replies() == []


@pytest.mark.django_db(transaction=True)
def test_simular_el_toque_de_un_boton(make_customer, webhook_url):  # noqa: F811
    customer = make_customer()
    broadcasts.create(K.INVITATION, None, Filters(), [customer.pk])
    sending.run_once()
    wamid = OutgoingMessage.objects.get().wamid

    call_command("whatsapp_simulate", "--url", webhook_url, "button", wamid)
    sending.run_once()

    assert state(customer) == N.GRANTED
    reply = OutgoingMessage.objects.get(kind=MessageKind.CONSENT_REPLY)
    assert (reply.status, reply.simulated) == (D.SENT, True)
    with pytest.raises(CommandError, match="no es de un aviso"):
        call_command("whatsapp_simulate", "--url", webhook_url, "button", reply.wamid)
