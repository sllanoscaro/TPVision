"""Efectos de los cambios de pedidos en sus rutas (tarea 5.5, señal `order_changed`)."""

from datetime import date
from decimal import Decimal

import pytest

from dispatch.models import Route, RouteStatus
from orders.models import Order, OrderStatus

from .conftest import DAY, order_ids, url

ORDERS = "/api/orders/"


@pytest.fixture
def draft(api, maps, dispatch_settings, kia, make_order):
    orders = [make_order(f"-38.{740 + i * 10},-72.600000", name=f"C{i + 1}", bags=4) for i in range(3)]
    body = api.post("/api/routes/", {"date": DAY.isoformat()}, format="json").json()
    assert (body["load_kg"], len(body["stops"])) == (180, 3)
    return orders


def transition(api, order: Order, to: str):
    response = api.post(f"{ORDERS}{order.pk}/transition/", {"to": to}, format="json")
    assert response.status_code == 200, response.json()
    return response.json()


def test_cancelación_después_de_generar_la_ruta(api, maps, draft):
    cancelled = draft[1]

    transition(api, cancelled, OrderStatus.CANCELLED)

    route = Route.objects.get(date=DAY)
    assert route.distance_m is None  # Se recalcula al leer, fuera de la transacción del pedido.
    body = api.get(url()).json()
    assert order_ids(body) == [draft[0].pk, draft[2].pk]
    assert [stop["position"] for stop in body["stops"]] == [1, 2]
    assert body["load_kg"] == 120
    a, c = draft[0].point, draft[2].point
    from .conftest import ORIGIN

    assert body["distance_m"] == sum(maps.distance(x, y) for x, y in [(ORIGIN, a), (a, c), (c, ORIGIN)])
    assert body["outside_orders"] == []


def test_cambio_de_fecha_saca_el_pedido(api, draft):
    response = api.patch(f"{ORDERS}{draft[0].pk}/", {"delivery_date": "2026-12-13"}, format="json")

    assert response.status_code == 200
    assert order_ids(api.get(url()).json()) == [draft[1].pk, draft[2].pk]


def test_dirección_con_ubicación_pendiente_saca_el_pedido(api, draft):
    api.patch(
        f"{ORDERS}{draft[0].pk}/",
        {"address": "Otra 123", "commune": "TEMUCO", "location_pending": True},
        format="json",
    )

    body = api.get(url()).json()
    assert draft[0].pk not in order_ids(body)
    assert [item["order_id"] for item in body["unlocated_orders"]] == [draft[0].pk]


def test_nueva_ubicación_recalcula_los_km(api, maps, draft):
    maps.locate("Los Aromos 45", "Temuco", "-38.800000", "-72.700000")
    token = api.post("/api/geo/preview/", {"address": "Los Aromos 45", "commune": "TEMUCO"}, format="json").json()[
        "location_token"
    ]
    before = api.get(url()).json()["distance_m"]

    api.patch(
        f"{ORDERS}{draft[0].pk}/",
        {"address": "Los Aromos 45", "commune": "TEMUCO", "location_token": token},
        format="json",
    )

    assert Route.objects.get(date=DAY).distance_m is None
    body = api.get(url()).json()
    assert order_ids(body) == [o.pk for o in draft]
    assert body["distance_m"] not in (None, before)


def test_agregar_bolsas_en_borrador_cambia_la_carga(api, draft, sack15):
    api.patch(f"{ORDERS}{draft[0].pk}/", {"lines": [{"product": sack15.pk, "quantity": 10}]}, format="json")

    body = api.get(url()).json()
    assert body["load_kg"] == 270
    assert len(body["stops"]) == 3


def test_pago_no_saca_el_pedido(api, draft):
    api.post(f"{ORDERS}{draft[0].pk}/payment/", {"is_paid": True}, format="json")

    assert len(api.get(url()).json()["stops"]) == 3


def test_entrega_marcada_desde_pedidos_termina_la_ruta(api, draft):
    assert api.post(url(suffix="start/")).status_code == 200

    for order in draft[:2]:
        transition(api, order, OrderStatus.DELIVERED)
        assert Route.objects.get(date=DAY).status == RouteStatus.IN_PROGRESS
    transition(api, draft[2], OrderStatus.RESCHEDULED)

    route = Route.objects.get(date=DAY)
    assert route.status == RouteStatus.FINISHED
    assert route.finished_at is not None
    assert route.frozen_km_per_liter == Decimal("10")
    assert route.frozen_diesel_price == 1000
    assert route.frozen_cost is not None
    body = api.get(url()).json()
    assert [stop["state"] for stop in body["stops"]] == ["DELIVERED", "DELIVERED", "NOT_DELIVERED"]
    assert body["allowed_actions"] == []


def test_pedido_reprogramado_entra_en_la_ruta_de_otra_fecha(api, draft, make_order):
    api.post(url(suffix="start/"))
    for order in draft[:2]:
        transition(api, order, OrderStatus.DELIVERED)
    transition(api, draft[2], OrderStatus.RESCHEDULED)
    finished = api.get(url()).json()

    api.patch(f"{ORDERS}{draft[2].pk}/", {"delivery_date": "2026-12-15"}, format="json")
    transition(api, draft[2], OrderStatus.CONFIRMED)
    new = api.post("/api/routes/", {"date": "2026-12-15"}, format="json")

    assert new.status_code == 201
    assert order_ids(new.json()) == [draft[2].pk]
    # La ruta terminada no cambia; solo el estado actual del pedido, que se informa tal cual.
    after = api.get(url()).json()
    without_status = lambda body: [{k: v for k, v in s.items() if k != "order_status"} for s in body["stops"]]  # noqa: E731
    assert without_status(after) == without_status(finished)
    assert {k: v for k, v in after.items() if k != "stops"} == {k: v for k, v in finished.items() if k != "stops"}
    assert after["stops"][2]["state"] == "NOT_DELIVERED"
    assert Route.objects.get(date=date(2026, 12, 15)).status == RouteStatus.DRAFT
