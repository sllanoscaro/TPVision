from datetime import datetime, timedelta
from unittest import mock

import pytest
from django.utils import timezone

from inventory.models import Shipment, StockAdjustment

from .conftest import S

pytestmark = pytest.mark.django_db

BASE = "/api/inventory/"


def today() -> str:
    return timezone.localdate().isoformat()


def post(api, path, body):
    return api.post(f"{BASE}{path}", body, format="json")


def levels_of(api, product) -> dict:
    return next(item for item in api.get(f"{BASE}stock/").json() if item["product_id"] == product.pk)


# --- Stock -------------------------------------------------------------------


def test_stock_de_todos_los_productos(api, pellet, andes, make_order):
    post(api, "shipments/", {"arrival_date": today(), "lines": [{"product": pellet.pk, "quantity": 10}]})
    make_order([(pellet, 14)], S.CONFIRMED)
    make_order([(andes, 3)], S.DELIVERED)

    response = api.get(f"{BASE}stock/")

    assert response.status_code == 200
    assert response.json() == [
        {"product_id": pellet.pk, "in_warehouse": 10, "committed": 14, "available": -4, "dispatched": 0},
        {"product_id": andes.pk, "in_warehouse": -3, "committed": 0, "available": -3, "dispatched": 3},
    ]


# --- Cargamentos -------------------------------------------------------------


def test_registrar_un_cargamento(api, pellet, andes):
    body = {
        "arrival_date": today(),
        "lines": [{"product": pellet.pk, "quantity": 80}, {"product": andes.pk, "quantity": 40}],
    }
    response = post(api, "shipments/", body)

    assert response.status_code == 201
    data = response.json()
    assert (data["type"], data["date"], data["voided_at"], data["bags"]) == ("shipment", today(), None, 120)
    assert data["lines"] == [
        {"product_id": pellet.pk, "product": "Pellet Sur 15 kg", "quantity": 80},
        {"product_id": andes.pk, "product": "Pellet Andes 18 kg", "quantity": 40},
    ]
    assert levels_of(api, andes)["in_warehouse"] == 40


@pytest.mark.parametrize(
    ("body", "errors"),
    [
        ({"lines": []}, {"lines": ["Agrega al menos un producto."]}),
        ({"lines": [{"product": "P", "quantity": ""}]}, None),
        ({"lines": [{"quantity": 2.5}]}, None),
        ({"arrival_date": "mañana"}, {"arrival_date": ["Usa una fecha con el formato AAAA-MM-DD."]}),
    ],
)
def test_cargamento_invalido_responde_400_en_español(api, pellet, body, errors):
    full = {"arrival_date": today(), "lines": [{"product": pellet.pk, "quantity": 10}], **body}
    response = post(api, "shipments/", full)

    assert response.status_code == 400
    if errors is not None:
        assert response.json() == errors
    else:
        assert set(response.json()["lines"]["0"]) == {"product", "quantity"}
    assert not Shipment.objects.exists()


def test_errores_por_linea(api, pellet, make_product):
    off = make_product(brand="Viejo", is_active=False)
    tomorrow = (timezone.localdate() + timedelta(days=1)).isoformat()
    response = post(
        api,
        "shipments/",
        {
            "arrival_date": tomorrow,
            "lines": [
                {"product": pellet.pk, "quantity": 5},
                {"product": pellet.pk, "quantity": 0},
                {"product": off.pk, "quantity": 3},
            ],
        },
    )

    assert response.status_code == 400
    assert response.json()["lines"] == {"1": {"quantity": ["La cantidad debe ser un número entero de bolsas mayor que cero."]}}
    response = post(
        api,
        "shipments/",
        {
            "arrival_date": tomorrow,
            "lines": [
                {"product": pellet.pk, "quantity": 5},
                {"product": pellet.pk, "quantity": 1},
                {"product": off.pk, "quantity": 3},
            ],
        },
    )
    assert response.json() == {
        "arrival_date": ["La fecha de llegada no puede ser posterior a hoy."],
        "lines": {
            "1": {"product": ["Pellet Sur 15 kg ya está en el cargamento: suma las bolsas en una línea."]},
            "2": {"product": ["Viejo 15 kg está desactivado: elige otro producto."]},
        },
    }


def test_anular_un_cargamento(api, pellet):
    shipment = post(api, "shipments/", {"arrival_date": today(), "lines": [{"product": pellet.pk, "quantity": 9}]})
    url = f"{BASE}shipments/{shipment.json()['id']}/void/"

    voided = api.post(url)
    assert voided.status_code == 200
    assert voided.json()["voided_at"] is not None
    assert levels_of(api, pellet)["in_warehouse"] == 0

    again = api.post(url)
    assert again.status_code == 409
    assert again.json() == {"detail": "Este cargamento ya está anulado.", "code": "already_voided"}
    assert api.post(f"{BASE}shipments/999999/void/").status_code == 404


# --- Ajustes -----------------------------------------------------------------


def test_registrar_un_ajuste(api, pellet):
    post(api, "shipments/", {"arrival_date": today(), "lines": [{"product": pellet.pk, "quantity": 120}]})

    response = post(api, "adjustments/", {"product": pellet.pk, "counted": 117, "expected": 120, "note": "3 bolsas mojadas"})

    assert response.status_code == 201
    data = response.json()
    assert {k: data[k] for k in ("type", "product", "counted", "expected", "difference", "note")} == {
        "type": "adjustment",
        "product": "Pellet Sur 15 kg",
        "counted": 117,
        "expected": 120,
        "difference": -3,
        "note": "3 bolsas mojadas",
    }
    assert data["date"] == today()
    assert levels_of(api, pellet)["in_warehouse"] == 117


def test_ajuste_sin_nota(api, pellet):
    response = post(api, "adjustments/", {"product": pellet.pk, "counted": 250, "expected": 0})
    assert response.status_code == 201
    assert (response.json()["difference"], response.json()["note"]) == (250, "")


@pytest.mark.parametrize("counted", ["", -1, 2.5, None])
def test_ajuste_invalido(api, pellet, counted):
    response = post(api, "adjustments/", {"product": pellet.pk, "counted": counted, "expected": 0})
    assert response.status_code == 400
    assert response.json() == {
        "counted": ["Ingresa la cantidad de bolsas contadas, como un número entero mayor o igual que cero."]
    }


def test_ajuste_con_conflictos(api, pellet):
    post(api, "shipments/", {"arrival_date": today(), "lines": [{"product": pellet.pk, "quantity": 120}]})

    changed = post(api, "adjustments/", {"product": pellet.pk, "counted": 117, "expected": 100})
    assert changed.status_code == 409
    assert changed.json()["code"] == "stock_changed"
    assert changed.json()["in_warehouse"] == 120

    matches = post(api, "adjustments/", {"product": pellet.pk, "counted": 120, "expected": 120})
    assert matches.status_code == 409
    assert matches.json()["code"] == "count_matches"
    assert not StockAdjustment.objects.exists()


def test_anular_un_ajuste(api, pellet):
    adjustment = post(api, "adjustments/", {"product": pellet.pk, "counted": 5, "expected": 0}).json()
    url = f"{BASE}adjustments/{adjustment['id']}/void/"

    assert api.post(url).json()["voided_at"] is not None
    assert levels_of(api, pellet)["in_warehouse"] == 0
    assert api.post(url).json()["code"] == "already_voided"


# --- Movimientos -------------------------------------------------------------


def at(moment: datetime):
    return mock.patch("django.utils.timezone.now", return_value=moment)


def test_movimientos_del_mas_reciente_al_mas_antiguo(api, pellet):
    tz = timezone.get_current_timezone()
    day = timezone.localdate()
    with at(datetime.combine(day - timedelta(days=2), datetime.min.time(), tz).replace(hour=9)):
        old_count = post(api, "adjustments/", {"product": pellet.pk, "counted": 50, "expected": 0}).json()
    with at(datetime.combine(day, datetime.min.time(), tz).replace(hour=8)):
        # Cargamento registrado hoy, pero llegado ayer: va después de lo de hoy.
        late = post(
            api,
            "shipments/",
            {"arrival_date": (day - timedelta(days=1)).isoformat(), "lines": [{"product": pellet.pk, "quantity": 7}]},
        ).json()
    with at(datetime.combine(day, datetime.min.time(), tz).replace(hour=10)):
        fresh = post(api, "shipments/", {"arrival_date": day.isoformat(), "lines": [{"product": pellet.pk, "quantity": 3}]}).json()
    with at(datetime.combine(day, datetime.min.time(), tz).replace(hour=11)):
        recount = post(api, "adjustments/", {"product": pellet.pk, "counted": 59, "expected": 60}).json()
        api.post(f"{BASE}shipments/{late['id']}/void/")

    body = api.get(f"{BASE}movements/").json()

    assert [(m["type"], m["id"]) for m in body["results"]] == [
        ("adjustment", recount["id"]),
        ("shipment", fresh["id"]),
        ("shipment", late["id"]),
        ("adjustment", old_count["id"]),
    ]
    assert body["has_more"] is False
    assert body["results"][2]["voided_at"] is not None


def test_paginacion_de_movimientos(api, pellet):
    for counted in range(1, 6):
        post(api, "adjustments/", {"product": pellet.pk, "counted": counted, "expected": counted - 1})

    first = api.get(f"{BASE}movements/", {"limit": 2}).json()
    second = api.get(f"{BASE}movements/", {"limit": 2, "offset": 2}).json()
    last = api.get(f"{BASE}movements/", {"limit": 2, "offset": 4}).json()

    assert [m["counted"] for m in first["results"]] == [5, 4]
    assert [m["counted"] for m in second["results"]] == [3, 2]
    assert [m["counted"] for m in last["results"]] == [1]
    assert (first["has_more"], second["has_more"], last["has_more"]) == (True, True, False)
    assert api.get(f"{BASE}movements/", {"offset": "x"}).status_code == 400


def test_sin_movimientos(api):
    assert api.get(f"{BASE}movements/").json() == {"results": [], "has_more": False}


# --- Acceso ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "stock/"),
        ("post", "shipments/"),
        ("post", "shipments/1/void/"),
        ("post", "adjustments/"),
        ("post", "adjustments/1/void/"),
        ("get", "movements/"),
    ],
)
def test_sin_sesion_responde_401_y_sin_autorizacion_403(anon_api, forbidden_api, method, path):
    assert getattr(anon_api, method)(f"{BASE}{path}", {}, format="json").status_code == 401
    assert getattr(forbidden_api, method)(f"{BASE}{path}", {}, format="json").status_code == 403
