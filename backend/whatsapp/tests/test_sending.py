"""Proceso de envío: cola, reintentos, orden y recuperación (tarea 3.2)."""

import threading
from datetime import timedelta

import pytest
from django.core.management import call_command
from django.db import connection, transaction
from django.utils import timezone

from orders import services as order_services
from orders.models import OrderStatus as S
from whatsapp import sending
from whatsapp.cloud_api import SendResult
from whatsapp.models import DeliveryStatus as D, MessageKind, OutgoingMessage


class RecordingSender:
    """Emisor de prueba: responde con los resultados dados, en orden (o éxito)."""

    simulated = False

    def __init__(self, *results: SendResult):
        self.results = list(results)
        self.calls: list[tuple] = []

    def _next(self, *call):
        self.calls.append(call)
        return self.results.pop(0) if self.results else SendResult(wamid=f"wamid.{len(self.calls)}")

    def send_template(self, phone, template, params):
        return self._next(phone, template)

    def send_text(self, phone, text):
        return self._next(phone, text)


TRANSIENT = SendResult(transient=True, error_code="130429", reason="Meta limitó la cantidad de envíos por segundo.")
PERMANENT = SendResult(error_code="131026", reason="El celular no puede recibir mensajes de WhatsApp.")


def make_ready(message: OutgoingMessage) -> None:
    OutgoingMessage.objects.filter(pk=message.pk).update(next_attempt_at=timezone.now() - timedelta(seconds=1))


@pytest.mark.django_db
def test_envio_exitoso(make_order):
    order = make_order(status=S.CONFIRMED)
    sender = RecordingSender()

    assert sending.run_once(sender) == 1

    message = OutgoingMessage.objects.get(order=order)
    assert (message.status, message.wamid, message.attempts) == (D.SENT, "wamid.1", 1)
    assert message.sent_at is not None and not message.simulated
    assert message.phone == order.customer.phone
    assert sender.calls == [(order.customer.phone, "pedido_confirmado")]


@pytest.mark.django_db
def test_error_transitorio_programa_un_reintento(make_order):
    order = make_order(status=S.CONFIRMED)

    sending.run_once(RecordingSender(TRANSIENT))

    message = OutgoingMessage.objects.get(order=order)
    assert (message.status, message.attempts, message.error_code) == (D.PENDING, 1, "130429")
    wait = message.next_attempt_at - timezone.now()
    assert timedelta(seconds=50) < wait <= timedelta(minutes=1)
    # Antes de la espera no se vuelve a tomar.
    assert sending.run_once(RecordingSender()) == 0

    make_ready(message)
    sending.run_once(RecordingSender())
    message.refresh_from_db()
    assert (message.status, message.attempts, message.error_reason) == (D.SENT, 2, "")


@pytest.mark.django_db
def test_intentos_agotados_queda_fallido_con_el_ultimo_motivo(make_order):
    order = make_order(status=S.CONFIRMED)
    message = OutgoingMessage.objects.get(order=order)
    last = SendResult(transient=True, error_code="http_503", reason="Meta respondió con un error temporal (HTTP 503).")
    delays = []
    for attempt in range(sending.MAX_ATTEMPTS):
        result = last if attempt == sending.MAX_ATTEMPTS - 1 else TRANSIENT
        sending.run_once(RecordingSender(result))
        message.refresh_from_db()
        if message.status == D.PENDING:
            delays.append(message.next_attempt_at - message.updated_at)
            make_ready(message)

    assert (message.status, message.attempts) == (D.FAILED, sending.MAX_ATTEMPTS)
    assert (message.error_code, message.error_reason) == ("http_503", last.reason)
    assert [round(d.total_seconds() / 60) for d in delays] == [1, 5, 15, 60, 180]


@pytest.mark.django_db
def test_error_permanente_sin_reintento(make_order):
    order = make_order(status=S.CONFIRMED)

    sending.run_once(RecordingSender(PERMANENT))

    message = OutgoingMessage.objects.get(order=order)
    assert (message.status, message.attempts, message.error_reason) == (D.FAILED, 1, PERMANENT.reason)


@pytest.mark.django_db
def test_un_envio_interrumpido_queda_fallido_sin_reenviarse(make_order):
    order = make_order(status=S.CONFIRMED)
    message = OutgoingMessage.objects.get(order=order)
    OutgoingMessage.objects.filter(pk=message.pk).update(status=D.SENDING, attempts=1)

    assert sending.recover_interrupted() == 1
    sender = RecordingSender()
    sending.run_once(sender)

    message.refresh_from_db()
    assert message.status == D.FAILED
    assert message.error_reason == sending.INTERRUPTED_REASON
    assert sender.calls == []


@pytest.mark.django_db
def test_el_aviso_de_reparto_espera_al_de_confirmacion(make_order):
    order = make_order(status=S.CONFIRMED)
    sending.run_once(RecordingSender(TRANSIENT))  # la confirmación queda esperando un reintento
    order_services.transition(order.pk, S.OUT_FOR_DELIVERY)

    assert sending.run_once(RecordingSender()) == 0  # el reparto no se adelanta

    confirm = OutgoingMessage.objects.get(order=order, template="pedido_confirmado")
    make_ready(confirm)
    sender = RecordingSender()
    sending.run_once(sender)
    sending.run_once(sender)
    assert [call[1] for call in sender.calls] == ["pedido_confirmado", "pedido_en_reparto"]


@pytest.mark.django_db
def test_avisos_de_pedidos_distintos_no_se_esperan(make_order):
    first = make_order(status=S.CONFIRMED)
    sending.run_once(RecordingSender(TRANSIENT))
    second = make_order(status=S.CONFIRMED, name="Pedro Soto")

    sender = RecordingSender()
    assert sending.run_once(sender) == 1
    assert sender.calls == [(second.customer.phone, "pedido_confirmado")]
    assert OutgoingMessage.objects.get(order=first).status == D.PENDING


@pytest.mark.django_db
def test_se_usa_el_celular_vigente_del_cliente(make_order):
    order = make_order(status=S.CONFIRMED)
    customer = order.customer
    customer.phone = "+56998765432"
    customer.save(update_fields=["phone"])

    sender = RecordingSender()
    sending.run_once(sender)

    assert sender.calls[0][0] == "+56998765432"
    assert OutgoingMessage.objects.get(order=order).phone == "+56998765432"


@pytest.mark.django_db
def test_respuesta_automatica_se_envia_como_texto():
    OutgoingMessage.objects.create(kind=MessageKind.AUTO_REPLY, phone="+56912345678", text="Hola")
    sender = RecordingSender()

    sending.run_once(sender)

    assert sender.calls == [("+56912345678", "Hola")]


@pytest.mark.django_db
def test_el_comando_usa_el_emisor_simulado_por_defecto(make_order, settings):
    settings.WHATSAPP_SENDER = "fake"
    order = make_order(status=S.CONFIRMED)

    call_command("whatsapp_worker", "--once")

    message = OutgoingMessage.objects.get(order=order)
    assert message.status == D.SENT and message.simulated and message.wamid.startswith("fake.")


@pytest.mark.django_db(transaction=True)
def test_dos_workers_no_toman_el_mismo_mensaje(make_order):
    order = make_order(status=S.CONFIRMED)
    locked = threading.Event()
    release = threading.Event()
    taken_by_other: list = []

    def other_worker():
        # Otra conexión: toma el lote y lo retiene bloqueado sin confirmar.
        try:
            with transaction.atomic():
                taken_by_other.extend(
                    OutgoingMessage.objects.select_for_update(skip_locked=True).filter(status=D.PENDING)
                )
                locked.set()
                release.wait(5)
        finally:
            connection.close()

    thread = threading.Thread(target=other_worker)
    thread.start()
    try:
        assert locked.wait(5)
        assert [m.order_id for m in taken_by_other] == [order.pk]
        assert sending.claim_batch() == []
    finally:
        release.set()
        thread.join()
    assert [m.order_id for m in sending.claim_batch()] == [order.pk]
