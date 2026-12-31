"""Clientes registrados por WhatsApp, por revisar (change pedidos-por-whatsapp)."""

import pytest

from customers.consent import set_shipment_notices
from customers.models import ConsentSource, Customer, ShipmentNotices

URL = "/api/customers/"


@pytest.fixture
def pending(make_customer):
    return make_customer(name="Ana Rojas", needs_review=True)


def test_guardar_la_ficha_conserva_la_marca(api, pending):
    body = {"address": "Los Aromos 45", "location_pending": True}
    response = api.patch(f"{URL}{pending.pk}/", body, format="json")
    assert response.status_code == 200
    assert response.json()["needs_review"] is True


def test_la_api_quita_la_marca_y_no_la_vuelve_a_poner(api, pending):
    url = f"{URL}{pending.pk}/"
    assert api.patch(url, {"needs_review": True}, format="json").status_code == 200
    assert api.patch(url, {"needs_review": False}, format="json").json()["needs_review"] is False
    response = api.patch(url, {"needs_review": True}, format="json")
    assert response.status_code == 400 and "needs_review" in response.json()
    assert not Customer.objects.get().needs_review


def test_un_cliente_registrado_en_la_app_no_queda_por_revisar(api, db):
    body = {"name": "Juan", "phone": "912345678", "address": "Uno 1", "commune": "PLC", "location_pending": True}
    assert api.post(URL, body | {"needs_review": True}, format="json").status_code == 400
    assert api.post(URL, body, format="json").json()["needs_review"] is False


def test_filtro_por_revisar_con_busqueda(api, pending, make_customer):
    make_customer(name="Ana Soto")
    make_customer(name="Pedro Díaz", needs_review=True)

    def names(**params):
        return [item["name"] for item in api.get(URL, params).json()]

    assert names(review="pending") == ["Ana Rojas", "Pedro Díaz"]
    assert names(review="pending", q="ana") == ["Ana Rojas"]
    assert api.get(URL, {"review": "otro"}).status_code == 400


def test_consentimiento_desde_el_formulario(pending):
    assert set_shipment_notices(pending, ShipmentNotices.GRANTED, ConsentSource.WHATSAPP_FORM)
    assert pending.shipment_notice_changes.get().source == "WHATSAPP_FORM"
