import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from orders.models import OrderEvent, OrderEventKind
from whatsapp.models import InboundMessage, MessageKind, OutgoingMessage


def status_event(order):
    return OrderEvent.objects.filter(order=order, kind=OrderEventKind.STATUS_CHANGE).last()


@pytest.mark.django_db
def test_no_se_pueden_crear_dos_avisos_para_el_mismo_evento(make_order):
    order = make_order()
    event = status_event(order)
    fields = {"kind": MessageKind.ORDER_STATUS, "order": order, "order_event": event, "template": "pedido_confirmado"}
    OutgoingMessage.objects.create(**fields)
    with pytest.raises(IntegrityError), transaction.atomic():
        OutgoingMessage.objects.create(**fields)


@pytest.mark.django_db
def test_no_se_pueden_guardar_dos_mensajes_entrantes_con_el_mismo_wamid():
    fields = {"wamid": "wamid.1", "phone": "+56912345678", "type": "text", "sent_at": timezone.now()}
    InboundMessage.objects.create(**fields)
    with pytest.raises(IntegrityError), transaction.atomic():
        InboundMessage.objects.create(**fields)


@pytest.mark.django_db
def test_un_aviso_de_pedido_exige_pedido_evento_y_plantilla(make_order):
    with pytest.raises(IntegrityError), transaction.atomic():
        OutgoingMessage.objects.create(kind=MessageKind.ORDER_STATUS, template="pedido_confirmado")


@pytest.mark.django_db
def test_una_respuesta_automatica_exige_texto_y_destinatario():
    with pytest.raises(IntegrityError), transaction.atomic():
        OutgoingMessage.objects.create(kind=MessageKind.AUTO_REPLY, text="Hola")
    OutgoingMessage.objects.create(kind=MessageKind.AUTO_REPLY, text="Hola", phone="+56912345678")
