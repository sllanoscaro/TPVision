"""Origen, versión, aceptación y corrección del cliente (change pedidos-por-whatsapp)."""

import threading
from datetime import date, time

import pytest
from django.db import IntegrityError, connection, transaction

from orders import services
from orders.models import Acceptance as A, Order, OrderEventKind as K, OrderSource, OrderStatus as S

URL = "/api/orders/"
DELIVERY = {"delivery_date": date(2026, 12, 17), "window_from": time(18), "window_to": time(21)}


@pytest.fixture
def pellet(make_product):
    return make_product(brand="Pellet Sur", unit_price=4500)


@pytest.fixture
def order(make_customer, pellet):
    return services.create_order(
        customer=make_customer(),
        lines=[{"product": pellet, "quantity": 10}],
        delivery_fee=2000,
        source=OrderSource.WHATSAPP,
        **DELIVERY,
    )


def kinds(order):
    return list(order.events.values_list("kind", flat=True))


@pytest.mark.django_db
def test_valores_de_un_pedido_del_administrador(make_customer, pellet):
    order = services.create_order(customer=make_customer(), lines=[{"product": pellet, "quantity": 1}], delivery_fee=0)
    order.refresh_from_db()
    assert (order.source, order.version, order.accepted_version, order.acceptance) == ("ADMIN", 1, None, A.NONE)


@pytest.mark.django_db
def test_la_base_pone_los_valores_si_la_app_anterior_no_los_envia(order):
    # Volver a la versión anterior no debe impedir crear pedidos.
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_name = 'orders_order' "
            "AND column_name IN ('source', 'version') AND column_default IS NOT NULL"
        )
        assert len(cursor.fetchall()) == 2


@pytest.mark.django_db
@pytest.mark.parametrize(
    "changes",
    [
        {"address": "Otra 123"},
        {"commune": "PLC"},
        {"delivery_date": date(2026, 12, 18)},
        {"window_from": time(17)},
        {"window_to": time(20)},
        {"delivery_fee": 0},
        {"adjustment": -500},
        {"lines": 12},
    ],
    ids=lambda changes: next(iter(changes)),
)
def test_cada_cambio_que_ve_el_cliente_sube_la_version(order, pellet, changes):
    if "lines" in changes:
        changes = {"lines": [{"product": pellet, "quantity": changes["lines"]}]}
    services.update_order(order.pk, changes, location_pending=True)
    order.refresh_from_db()
    assert order.version == 2


@pytest.mark.django_db
def test_guardar_sin_cambios_no_sube_la_version(order, pellet):
    services.update_order(order.pk, {"lines": [{"product": pellet, "quantity": 10}], **DELIVERY})
    services.set_paid(order.pk, True)
    order.refresh_from_db()
    assert order.version == 1


@pytest.mark.django_db
def test_corregir_solo_la_ubicacion_no_sube_la_version(order):
    from geo.google import GeocodeResult
    from geo.location import make_token
    from geo.points import Point

    result = GeocodeResult(formatted_address="Av. Alemania 0123", point=Point.of("-38.7", "-72.6"))
    services.update_order(order.pk, {}, location_token=make_token(order.address, order.commune, result))
    order.refresh_from_db()
    assert (order.location_status, order.version) == ("LOCATED", 1)


@pytest.mark.django_db
def test_aceptar_repetir_y_aceptar_una_version_anterior(order):
    assert services.accept_by_customer(order.pk, 1) is True
    assert services.accept_by_customer(order.pk, 1) is False
    order.refresh_from_db()
    assert (order.acceptance, order.status) == (A.CURRENT, S.PENDING)
    assert kinds(order) == [K.STATUS_CHANGE, K.CUSTOMER_ACCEPTED]

    services.update_order(order.pk, {"adjustment": -500})
    order.refresh_from_db()
    assert order.acceptance == A.OUTDATED
    with pytest.raises(services.OrderConflict) as conflict:
        services.accept_by_customer(order.pk, 1)
    assert conflict.value.code == "outdated"


@pytest.mark.django_db
def test_se_acepta_confirmado_pero_no_cancelado(order):
    services.transition(order.pk, S.CONFIRMED)
    assert services.accept_by_customer(order.pk, 1) is True
    services.transition(order.pk, S.CANCELLED)
    with pytest.raises(services.OrderConflict) as conflict:
        services.accept_by_customer(order.pk, 1)
    assert conflict.value.code == "not_open"


def correct(order, version=1, **changes):
    values = {"lines": [{"product": order.lines.first().product, "quantity": 15}], **DELIVERY, **changes}
    return services.correct_by_customer(order.pk, version, **values)


@pytest.mark.django_db
def test_corregir_conserva_el_precio_y_registra_antes_y_despues(order, pellet, make_product):
    services.accept_by_customer(order.pk, 1)
    type(pellet).objects.filter(pk=pellet.pk).update(unit_price=5000)
    pellet.refresh_from_db()
    other = make_product(brand="Otro", unit_price=3000)

    corrected = correct(
        order,
        lines=[{"product": pellet, "quantity": 15}, {"product": other, "quantity": 2}],
        delivery_date=date(2026, 12, 18),
    )

    assert (corrected.pk, corrected.status, corrected.version, corrected.acceptance) == (
        order.pk, S.PENDING, 2, A.OUTDATED,
    )
    assert list(corrected.lines.values_list("quantity", "unit_price")) == [(15, 4500), (2, 3000)]
    detail = corrected.events.get(kind=K.CUSTOMER_CORRECTED).detail
    assert detail["version"] == 2
    assert [line["quantity"] for line in detail["before"]["lines"]] == [10]
    assert [line["quantity"] for line in detail["after"]["lines"]] == [15, 2]
    assert (detail["before"]["delivery_date"], detail["after"]["delivery_date"]) == ("2026-12-17", "2026-12-18")
    assert (detail["after"]["window_from"], detail["after"]["window_to"]) == ("18:00", "21:00")


@pytest.mark.django_db
def test_corregir_sin_cambios_no_deja_registro(order):
    assert correct(order, lines=[{"product": order.lines.get().product, "quantity": 10}]).version == 1
    assert kinds(order) == [K.STATUS_CHANGE]


@pytest.mark.django_db
def test_no_se_corrige_una_version_anterior_ni_un_pedido_confirmado(order):
    services.update_order(order.pk, {"adjustment": -500})
    with pytest.raises(services.OrderConflict) as conflict:
        correct(order, version=1)
    assert conflict.value.code == "outdated"
    services.transition(order.pk, S.CONFIRMED)
    with pytest.raises(services.OrderConflict) as conflict:
        correct(order, version=2)
    assert conflict.value.code == "not_open"


@pytest.mark.django_db
def test_la_base_rechaza_una_aceptacion_inconsistente(order):
    from django.utils import timezone

    for fields in ({"accepted_version": 1}, {"accepted_version": 2, "accepted_at": timezone.now()}, {"source": "X"}):
        with pytest.raises(IntegrityError), transaction.atomic():
            Order.objects.filter(pk=order.pk).update(**fields)


@pytest.mark.django_db(transaction=True)
def test_una_edicion_y_una_aceptacion_simultaneas(order):
    """La aceptación espera a la edición en curso y ya no encuentra la versión 1."""
    outcome: list = []

    def accept():
        try:
            outcome.append(services.accept_by_customer(order.pk, 1))
        except services.OrderConflict as conflict:
            outcome.append(conflict.code)
        finally:
            connection.close()

    thread = threading.Thread(target=accept)
    with transaction.atomic():
        services.update_order(order.pk, {"adjustment": -500})
        thread.start()
        thread.join(timeout=0.5)
        assert outcome == []  # Sigue esperando el bloqueo.
    thread.join(timeout=10)

    assert outcome == ["outdated"]
    order.refresh_from_db()
    assert (order.version, order.accepted_version) == (2, None)


# --- API -----------------------------------------------------------------------


def test_la_api_expone_origen_y_aceptacion(api, order):
    services.accept_by_customer(order.pk, 1)
    for body in (api.get(URL).json()[0], api.get(f"{URL}{order.pk}/").json()):
        assert (body["source"], body["acceptance"]) == ("WHATSAPP", "CURRENT")
        assert body["accepted_at"]


def test_el_origen_no_se_edita(api, order):
    response = api.patch(f"{URL}{order.pk}/", {"source": "ADMIN", "adjustment": -100}, format="json")
    assert response.status_code == 200
    assert (response.json()["source"], response.json()["adjustment"]) == ("WHATSAPP", -100)


def test_filtro_por_origen_combinado(api, order, make_customer, pellet):
    services.create_order(customer=make_customer(), lines=[{"product": pellet, "quantity": 1}], delivery_fee=0)

    def ids(**params):
        return [item["id"] for item in api.get(URL, params).json()]

    assert ids(source="whatsapp") == [order.pk]
    assert ids(source="whatsapp", status="PENDING") == [order.pk]
    assert ids(source="whatsapp", status="CONFIRMED") == []
    assert api.get(URL, {"source": "otro"}).status_code == 400


def test_contador_de_pendientes(api, order, make_customer, pellet):
    services.create_order(customer=make_customer(), lines=[{"product": pellet, "quantity": 1}], delivery_fee=0)
    assert api.get(f"{URL}whatsapp-pending/").json() == {"count": 1}
    services.transition(order.pk, S.CONFIRMED)
    assert api.get(f"{URL}whatsapp-pending/").json() == {"count": 0}


def test_contador_sin_acceso(anon_api):
    assert anon_api.get(f"{URL}whatsapp-pending/").status_code == 401


def test_contador_sin_autorizacion(forbidden_api):
    assert forbidden_api.get(f"{URL}whatsapp-pending/").status_code == 403
