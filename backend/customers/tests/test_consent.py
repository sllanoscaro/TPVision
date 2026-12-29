"""Consentimiento para avisos de cargamento."""

import threading
from datetime import timedelta

import pytest
from django.db import connection, transaction
from django.utils import timezone

from customers.consent import set_shipment_notices
from customers.models import ConsentSource as Src, Customer, ShipmentNotices as N

URL = "/api/customers/"
VALID = {
    "name": "María José Pérez",
    "phone": "9 1234 5678",
    "address": "Av. Alemania 0123",
    "commune": "TEMUCO",
    "location_pending": True,
}


def history(customer):
    return list(customer.shipment_notice_changes.values_list("status", "source"))


def test_parte_sin_respuesta(make_customer):
    customer = make_customer()
    assert customer.shipment_notices == N.UNSET
    assert history(customer) == []


def test_cada_cambio_queda_en_el_historial(make_customer):
    customer = make_customer()
    start = timezone.now() - timedelta(days=20)

    assert set_shipment_notices(customer, N.GRANTED, Src.WHATSAPP_BUTTON, start)
    assert set_shipment_notices(customer, N.WITHDRAWN, Src.ADMIN)

    customer.refresh_from_db()
    assert (customer.shipment_notices, customer.shipment_notices_source) == (N.WITHDRAWN, Src.ADMIN)
    assert history(customer) == [(N.GRANTED, Src.WHATSAPP_BUTTON), (N.WITHDRAWN, Src.ADMIN)]
    assert customer.shipment_notice_changes.first().changed_at == start


def test_repetir_o_llegar_tarde_no_cambia_nada(make_customer):
    customer = make_customer()
    now = timezone.now()
    set_shipment_notices(customer, N.WITHDRAWN, Src.WHATSAPP_BUTTON, now)

    assert not set_shipment_notices(customer, N.WITHDRAWN, Src.ADMIN)
    assert not set_shipment_notices(customer, N.GRANTED, Src.WHATSAPP_BUTTON, now - timedelta(minutes=5))

    customer.refresh_from_db()
    assert (customer.shipment_notices, customer.shipment_notices_at) == (N.WITHDRAWN, now)
    assert len(history(customer)) == 1


def test_un_toque_en_el_mismo_segundo_vale(make_customer):
    customer = make_customer()
    now = timezone.now().replace(microsecond=400_000)
    set_shipment_notices(customer, N.GRANTED, Src.ADMIN, now)

    assert set_shipment_notices(customer, N.WITHDRAWN, Src.WHATSAPP_BUTTON, now.replace(microsecond=0))


@pytest.mark.django_db(transaction=True)
def test_dos_cambios_simultaneos_no_se_pisan(make_customer):
    customer = make_customer()
    held, results = threading.Event(), []

    def other():
        try:
            held.wait(5)
            results.append(set_shipment_notices(Customer(pk=customer.pk), N.GRANTED, Src.WHATSAPP_BUTTON))
        finally:
            connection.close()

    thread = threading.Thread(target=other)
    thread.start()
    with transaction.atomic():
        assert set_shipment_notices(customer, N.GRANTED, Src.ADMIN)
        held.set()
        thread.join(0.3)
        assert thread.is_alive()  # Espera el bloqueo de la fila.
    thread.join(5)

    assert results == [False]
    assert history(customer) == [(N.GRANTED, Src.ADMIN)]


def test_registrar_con_y_sin_la_casilla(api):
    without = api.post(URL, VALID, format="json").json()
    unchecked = api.post(URL, {**VALID, "phone": "987654321", "accepts_shipment_notices": False}, format="json").json()
    accepted = api.post(URL, {**VALID, "phone": "987654322", "accepts_shipment_notices": True}, format="json").json()

    assert without["shipment_notices"] == {"status": "UNSET", "changed_at": None, "source": ""}
    assert unchecked["shipment_notices"]["status"] == "UNSET"
    assert (accepted["shipment_notices"]["status"], accepted["shipment_notices"]["source"]) == ("GRANTED", "ADMIN")
    assert accepted["shipment_notices"]["changed_at"]


def test_suscribir_y_dar_de_baja_desde_la_ficha(api, make_customer):
    url = f"{URL}{make_customer().pk}/"

    assert api.patch(url, {"accepts_shipment_notices": True}, format="json").json()["shipment_notices"]["status"] == "GRANTED"
    body = api.patch(url, {"accepts_shipment_notices": False}, format="json").json()
    assert (body["shipment_notices"]["status"], body["shipment_notices"]["source"]) == ("WITHDRAWN", "ADMIN")


def test_guardar_sin_el_campo_no_lo_cambia(api, make_customer):
    customer = make_customer()
    set_shipment_notices(customer, N.WITHDRAWN, Src.WHATSAPP_BUTTON)

    response = api.patch(f"{URL}{customer.pk}/", {"name": "Otro nombre", "location_pending": True}, format="json")

    assert response.status_code == 200
    assert response.json()["shipment_notices"]["status"] == "WITHDRAWN"


def test_una_baja_durante_el_guardado_no_se_pisa(make_customer):
    from customers.serializers import CustomerSerializer

    customer = make_customer()
    set_shipment_notices(customer, N.GRANTED, Src.ADMIN)
    stale = Customer.objects.get(pk=customer.pk)
    set_shipment_notices(customer, N.WITHDRAWN, Src.WHATSAPP_BUTTON)

    serializer = CustomerSerializer(stale, data={"name": "Nuevo"}, partial=True)
    serializer.is_valid(raise_exception=True)
    serializer.save()

    customer.refresh_from_db()
    assert (customer.name, customer.name_search, customer.shipment_notices) == ("Nuevo", "nuevo", N.WITHDRAWN)


def test_filtro_de_suscritos(api, make_customer):
    for name, status in (("Ana Soto", N.GRANTED), ("Ana Díaz", N.WITHDRAWN), ("Luis Soto", N.GRANTED)):
        set_shipment_notices(make_customer(name=name), status, Src.ADMIN)
    make_customer(name="Ana Rojas")

    def names(query):
        return [c["name"] for c in api.get(f"{URL}?{query}").json()]

    assert names("shipment_notices=granted") == ["Ana Soto", "Luis Soto"]
    assert names("shipment_notices=granted&q=ana") == ["Ana Soto"]
    assert api.get(f"{URL}?shipment_notices=otro").status_code == 400
