from datetime import timedelta
from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from products.models import Product

URL = "/api/products/"
VALID = {"brand": "Pellet Sur", "weight_kg": 15, "unit_price": 4500}

pytestmark = pytest.mark.django_db


def detail(product_id: int) -> str:
    return f"{URL}{product_id}/"


# --- Restricciones de la base ---------------------------------------------


def test_la_base_rechaza_la_misma_marca_y_peso_sin_distinguir_mayusculas_ni_espacios(make_product):
    make_product(brand="Pellet Sur", weight_kg=Decimal("15"))
    with pytest.raises(IntegrityError), transaction.atomic():
        make_product(brand="  pellet sur ", weight_kg=Decimal("15.00"))


def test_la_base_acepta_la_misma_marca_con_otro_peso(make_product):
    make_product(brand="Pellet Sur", weight_kg=Decimal("15"))
    make_product(brand="Pellet Sur", weight_kg=Decimal("18"))
    assert Product.objects.count() == 2


@pytest.mark.parametrize(("field", "value"), [("unit_price", 0), ("unit_price", -1), ("weight_kg", 0)])
def test_la_base_rechaza_precio_o_peso_no_positivos(make_product, field, value):
    with pytest.raises(IntegrityError), transaction.atomic():
        make_product(**{field: value})


def test_etiqueta_del_producto(make_product):
    assert make_product(brand="Pellet Sur", weight_kg=Decimal("15.50")).label == "Pellet Sur 15,5 kg"
    assert make_product(brand="Pellet Sur", weight_kg=Decimal("18")).label == "Pellet Sur 18 kg"


# --- API ---------------------------------------------------------------------


def test_registro_de_un_producto(api):
    response = api.post(URL, VALID, format="json")

    assert response.status_code == 201
    body = response.json()
    assert body["is_active"] is True
    assert body["weight_kg"] == 15
    assert body["label"] == "Pellet Sur 15 kg"
    assert [p["label"] for p in api.get(URL).json()] == ["Pellet Sur 15 kg"]


def test_peso_con_decimales(api):
    response = api.post(URL, {**VALID, "weight_kg": "15.5"}, format="json")

    assert response.status_code == 201
    assert response.json()["weight_kg"] == 15.5


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("weight_kg", None, "no puede ser nulo"),
        ("weight_kg", "", "peso"),
        ("weight_kg", 0, "El peso debe ser mayor que cero."),
        ("weight_kg", -5, "El peso debe ser mayor que cero."),
        ("unit_price", None, "no puede ser nulo"),
        ("unit_price", "", "precio"),
        ("unit_price", 0, "El precio debe ser mayor que cero."),
        ("unit_price", -100, "El precio debe ser mayor que cero."),
        ("unit_price", 4500.5, "sin decimales"),
        ("unit_price", "4500,5", "sin decimales"),
    ],
)
def test_datos_invalidos(api, field, value, message):
    response = api.post(URL, {**VALID, field: value}, format="json")

    assert response.status_code == 400
    assert message in response.json()[field][0]
    assert not Product.objects.exists()


@pytest.mark.parametrize("missing", ["brand", "weight_kg", "unit_price"])
def test_datos_obligatorios(api, missing):
    data = {key: value for key, value in VALID.items() if key != missing}

    response = api.post(URL, data, format="json")

    assert response.status_code == 400
    assert response.json()[missing] == ["Este campo es requerido."]


def test_producto_repetido(api, make_product):
    make_product(brand="Pellet Sur", weight_kg=Decimal("15"))

    response = api.post(URL, {**VALID, "brand": "pellet sur"}, format="json")

    assert response.status_code == 400
    assert "ya existe" in response.json()["brand"][0]
    assert Product.objects.count() == 1


def test_misma_marca_con_otro_peso(api, make_product):
    make_product(brand="Pellet Sur", weight_kg=Decimal("15"))

    response = api.post(URL, {**VALID, "weight_kg": 18}, format="json")

    assert response.status_code == 201


def test_editar_hacia_un_producto_repetido(api, make_product):
    make_product(brand="Pellet Sur", weight_kg=Decimal("15"))
    other = make_product(brand="Pellet Sur", weight_kg=Decimal("18"))

    response = api.patch(detail(other.pk), {"weight_kg": 15}, format="json")

    assert response.status_code == 400
    assert "ya existe" in response.json()["brand"][0]


def test_repetido_simultaneo_lo_detecta_la_base(api, make_product, monkeypatch):
    from products import serializers

    make_product(brand="Pellet Sur", weight_kg=Decimal("15"))
    monkeypatch.setattr(serializers.ProductSerializer, "validate", lambda self, attrs: attrs)

    response = api.post(URL, {**VALID, "brand": "PELLET SUR"}, format="json")

    assert response.status_code == 400
    assert "ya existe" in response.json()["brand"][0]


def test_editar_precio_y_desactivar(api, make_product):
    product = make_product(unit_price=4500)

    response = api.patch(detail(product.pk), {"unit_price": 4800, "is_active": False}, format="json")

    assert response.status_code == 200
    product.refresh_from_db()
    assert (product.unit_price, product.is_active) == (4800, False)


def test_filtro_de_activos(api, make_product):
    make_product(brand="Activo")
    make_product(brand="Inactivo", is_active=False)

    assert [p["brand"] for p in api.get(URL).json()] == ["Activo", "Inactivo"]
    assert [p["brand"] for p in api.get(URL, {"active": "1"}).json()] == ["Activo"]


def test_eliminar_un_producto_sin_uso(api, make_product):
    product = make_product()

    assert api.delete(detail(product.pk)).status_code == 204
    assert not Product.objects.exists()


@pytest.mark.parametrize(
    ("method", "path"),
    [("get", URL), ("post", URL), ("get", "{id}"), ("patch", "{id}"), ("delete", "{id}")],
)
def test_sin_sesion_responde_401_y_sin_autorizacion_403(
    anon_api, forbidden_api, make_product, method, path
):
    product = make_product()
    url = detail(product.pk) if path == "{id}" else path

    assert getattr(anon_api, method)(url, VALID, format="json").status_code == 401
    assert getattr(forbidden_api, method)(url, VALID, format="json").status_code == 403
    assert Product.objects.count() == 1


# --- Eliminación con movimientos de stock --------------------------------------

STOCK_USED = "Este producto tiene pedidos o movimientos de stock y no se puede eliminar. Puedes desactivarlo."


def assert_not_deleted(api, product):
    response = api.delete(detail(product.pk))
    assert response.status_code == 409
    assert response.json() == {"detail": STOCK_USED, "code": "used_in_orders"}
    assert Product.objects.filter(pk=product.pk).exists()


def test_no_se_elimina_un_producto_con_un_cargamento_anulado(api, make_product):
    from inventory import services as inventory_services

    product = make_product()
    shipment = inventory_services.register_shipment(
        arrival_date=timezone.localdate() - timedelta(days=1), lines=[{"product": product, "quantity": 10}]
    )
    inventory_services.void_shipment(shipment.pk)

    assert_not_deleted(api, product)
    assert api.patch(detail(product.pk), {"is_active": False}, format="json").status_code == 200


def test_no_se_elimina_un_producto_con_un_ajuste(api, make_product):
    assert_not_deleted(api, make_product(stock=25))
