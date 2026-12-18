from datetime import date
from unittest import mock

import pytest

from .conftest import TODAY, S, history
from .test_projection import LAST_6, LY

pytestmark = pytest.mark.django_db

URL = "/api/forecast/"


@pytest.fixture(autouse=True)
def today():
    with mock.patch("django.utils.timezone.localdate", return_value=TODAY):
        yield


def test_sin_sesion_401(anon_api):
    assert anon_api.get(URL).status_code == 401


def test_cuenta_no_autorizada_403(forbidden_api):
    assert forbidden_api.get(URL).status_code == 403


def test_ambos_criterios(api, make_product, make_order):
    history((*LY, 600), (date(2026, 1, 12), date(2026, 10, 30), 0), (*LAST_6, 210))
    product = make_product(stock=250)
    make_order(80, S.CONFIRMED, delivery_date=date(2026, 12, 20), product=product)
    response = api.get(URL)
    assert response.status_code == 200
    assert response.json() == {
        "window": {"from": "2026-12-12", "to": "2027-01-10"},
        "projection": 600,
        "range": {"low": 150, "high": 600},
        "committed": {"bags": 80, "orders": 1},
        "estimate": {"bags": 600, "method": "last_year"},
        "last_year": {"bags": 600, "sold": 600, "from": "2025-12-13", "to": "2026-01-11", "growth_factor": None},
        "recent": {"bags": 150, "sold": 210, "from": "2026-10-31", "to": "2026-12-11"},
        "stock": {"in_warehouse": 250, "difference": 350, "stale": False},
    }


def test_con_factor_de_crecimiento(api):
    history(
        (date(2025, 9, 13), date(2025, 12, 12), 1000),
        (*LY, 600),
        (date(2026, 1, 12), date(2026, 9, 11), 0),
        (date(2026, 9, 12), date(2026, 12, 11), 1100),
    )
    data = api.get(URL).json()
    assert data["last_year"]["growth_factor"] == 1.1
    assert (data["last_year"]["bags"], data["last_year"]["sold"], data["projection"]) == (660, 600, 660)


def test_solo_ritmo_reciente(api):
    history((*LAST_6, 210))
    data = api.get(URL).json()
    assert data["estimate"] == {"bags": 150, "method": "recent"}
    assert (data["last_year"], data["range"], data["projection"]) == (None, None, 150)


def test_sin_datos(api, make_order):
    make_order(30, S.CONFIRMED, delivery_date=date(2026, 12, 20))
    data = api.get(URL).json()
    assert data["estimate"] is None and data["last_year"] is None and data["recent"] is None
    assert (data["projection"], data["range"], data["committed"]) == (30, None, {"bags": 30, "orders": 1})
    assert data["stock"] == {"in_warehouse": 0, "difference": 30, "stale": False}
