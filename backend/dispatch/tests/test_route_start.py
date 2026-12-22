"""Iniciar el reparto y marcar paradas (tarea 5.6)."""

import pytest

from dispatch.models import Route, RouteStatus
from orders import services as order_services
from orders.models import Order, OrderEventKind, OrderStatus

from .conftest import DAY, order_ids, url


@pytest.fixture
def draft(api, maps, dispatch_settings, kia, make_order):
    orders = [make_order(f"-38.{740 + i * 10},-72.600000", name=f"C{i + 1}", bags=2) for i in range(4)]
    api.post("/api/routes/", {"date": DAY.isoformat()}, format="json")
    return orders


def statuses(orders) -> list[str]:
    return [Order.objects.get(pk=o.pk).status for o in orders]


def test_salida_a_repartir(api, draft):
    response = api.post(url(suffix="start/"))

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "IN_PROGRESS"
    assert body["allowed_actions"] == ["record_outcome"]
    assert [stop["state"] for stop in body["stops"]] == ["PENDING"] * 4
    assert (body["pending_count"], body["delivered_count"]) == (4, 0)
    assert statuses(draft) == [OrderStatus.OUT_FOR_DELIVERY] * 4
    for order in draft:
        last = order.events.filter(kind=OrderEventKind.STATUS_CHANGE).last()
        assert (last.from_status, last.to_status) == (OrderStatus.CONFIRMED, OrderStatus.OUT_FOR_DELIVERY)
    route = Route.objects.get(date=DAY)
    assert route.started_at is not None
    # El orden queda fijo.
    reorder = api.patch(url(), {"stop_order": [o.pk for o in reversed(draft)]}, format="json")
    assert reorder.status_code == 409


def test_ruta_sin_paradas(api, maps, dispatch_settings, kia, make_order):
    make_order(None)
    api.post("/api/routes/", {"date": DAY.isoformat()}, format="json")

    response = api.post(url(suffix="start/"))

    assert response.status_code == 409
    assert response.json() == {"detail": "No hay pedidos para repartir.", "code": "no_stops"}
    assert Route.objects.get(date=DAY).status == RouteStatus.DRAFT


def test_carga_excedida_no_inicia(api, maps, dispatch_settings, kia, make_order):
    orders = [make_order(bags=40)]  # 600 kg con solo el vehículo de 450 kg
    api.post("/api/routes/", {"date": DAY.isoformat()}, format="json")

    response = api.post(url(suffix="start/"))

    assert response.status_code == 409
    assert response.json()["code"] == "over_capacity"
    assert statuses(orders) == [OrderStatus.CONFIRMED]


def test_km_pendientes_no_inicia(api, maps, draft):
    Route.objects.filter(date=DAY).update(distance_m=None)
    maps.down = True

    response = api.post(url(suffix="start/"))

    assert response.status_code == 409
    assert response.json()["code"] == "km_pending"
    assert statuses(draft) == [OrderStatus.CONFIRMED] * 4


def test_sin_vehículo_no_inicia(api, draft):
    Route.objects.filter(date=DAY).update(vehicle=None)

    response = api.post(url(suffix="start/"))

    assert response.json()["code"] == "no_vehicle"


def test_transición_rechazada_revierte_todo(api, draft, monkeypatch):
    real = order_services.transition

    def failing(order_id, to_status):
        if order_id == draft[2].pk:
            raise order_services.OrderConflict("No.", "transition_not_allowed")
        return real(order_id, to_status)

    monkeypatch.setattr(order_services, "transition", failing)

    response = api.post(url(suffix="start/"))

    assert response.status_code == 409
    assert statuses(draft) == [OrderStatus.CONFIRMED] * 4
    assert Route.objects.get(date=DAY).status == RouteStatus.DRAFT


def test_parada_entregada_y_cliente_ausente(api, draft):
    api.post(url(suffix="start/"))

    delivered = api.post(url(suffix=f"stops/{draft[1].pk}/outcome/"), {"delivered": True}, format="json")
    absent = api.post(url(suffix=f"stops/{draft[2].pk}/outcome/"), {"delivered": False}, format="json")

    assert (delivered.status_code, absent.status_code) == (200, 200)
    body = absent.json()
    assert [stop["state"] for stop in body["stops"]] == ["PENDING", "DELIVERED", "NOT_DELIVERED", "PENDING"]
    assert (body["pending_count"], body["delivered_count"]) == (2, 1)
    assert statuses(draft[1:3]) == [OrderStatus.DELIVERED, OrderStatus.RESCHEDULED]
    events = list(Order.objects.get(pk=draft[2].pk).events.values_list("to_status", flat=True))
    assert events[-2:] == [OrderStatus.OUT_FOR_DELIVERY, OrderStatus.RESCHEDULED]


def test_última_parada_termina_la_ruta(api, draft):
    api.post(url(suffix="start/"))

    for order in draft[:-1]:
        api.post(url(suffix=f"stops/{order.pk}/outcome/"), {"delivered": True}, format="json")
    body = api.post(url(suffix=f"stops/{draft[-1].pk}/outcome/"), {"delivered": False}, format="json").json()

    assert body["status"] == "FINISHED"
    assert body["allowed_actions"] == []
    assert body["pending_count"] == 0


def test_pedido_ya_pagado_se_finaliza_al_entregarlo(api, draft):
    order_services.set_paid(draft[0].pk, True)
    api.post(url(suffix="start/"))

    body = api.post(url(suffix=f"stops/{draft[0].pk}/outcome/"), {"delivered": True}, format="json").json()

    assert Order.objects.get(pk=draft[0].pk).status == OrderStatus.FINALIZED
    assert body["stops"][0]["state"] == "DELIVERED"
    assert body["delivered_count"] == 1


def test_marcar_dos_veces(api, draft):
    api.post(url(suffix="start/"))
    api.post(url(suffix=f"stops/{draft[0].pk}/outcome/"), {"delivered": True}, format="json")

    again = api.post(url(suffix=f"stops/{draft[0].pk}/outcome/"), {"delivered": False}, format="json")

    assert again.status_code == 409
    assert again.json()["code"] == "transition_not_allowed"
    assert statuses(draft[:1]) == [OrderStatus.DELIVERED]


def test_marcar_en_borrador_o_un_pedido_ajeno(api, draft, make_order):
    in_draft = api.post(url(suffix=f"stops/{draft[0].pk}/outcome/"), {"delivered": True}, format="json")
    assert in_draft.json()["code"] == "not_in_progress"

    api.post(url(suffix="start/"))
    other = make_order()
    foreign = api.post(url(suffix=f"stops/{other.pk}/outcome/"), {"delivered": True}, format="json")
    assert foreign.json()["code"] == "stop_not_found"

    assert api.post(url(suffix=f"stops/{draft[0].pk}/outcome/"), {}, format="json").status_code == 400


def test_orden_de_las_paradas_en_curso(api, draft):
    api.post(url(suffix="start/"))

    assert order_ids(api.get(url()).json()) == [o.pk for o in draft]


def test_iniciar_el_reparto_no_verifica_el_stock(api, draft):
    """Las bolsas de la ruta ya estaban comprometidas: aunque el disponible sea
    negativo, el reparto se inicia sin aviso de stock."""
    from inventory import stock
    from inventory.models import StockAdjustment

    product = draft[0].lines.get().product
    in_warehouse = stock.levels([product.pk])[product.pk].in_warehouse
    StockAdjustment.objects.create(product=product, counted=0, expected=in_warehouse, difference=-in_warehouse)
    assert stock.levels([product.pk])[product.pk].available == -8

    response = api.post(url(suffix="start/"))

    assert response.status_code == 200
    assert statuses(draft) == [OrderStatus.OUT_FOR_DELIVERY] * 4
    assert not any(o.events.filter(kind=OrderEventKind.STOCK_SHORTAGE).exists() for o in draft)


def test_iniciar_el_reparto_avisa_a_cada_cliente(api, draft):
    """Cruce con la app whatsapp: cada pedido que sale a repartir genera su aviso."""
    from whatsapp.models import OutgoingMessage

    api.post(url(suffix="start/"))

    for order in draft:
        assert OutgoingMessage.objects.filter(order=order, template="pedido_en_reparto").count() == 1
