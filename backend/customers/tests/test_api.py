from unittest import mock

import pytest
from django.db import IntegrityError

from customers.models import Customer

URL = "/api/customers/"

VALID = {
    "name": "María José Pérez",
    "phone": "9 1234 5678",
    "address": "Av. Alemania 0123",
    "commune": "TEMUCO",
    "location_pending": True,
}


def detail(customer_id: int) -> str:
    return f"{URL}{customer_id}/"


def names(response) -> list[str]:
    return [item["name"] for item in response.json()]


# --- Registro --------------------------------------------------------------


def test_registro_con_datos_completos(api):
    response = api.post(URL, VALID, format="json")

    assert response.status_code == 201
    body = response.json()
    assert body["phone"] == "+56912345678"
    assert body["is_active"] is True
    assert names(api.get(URL)) == ["María José Pérez"]


@pytest.mark.parametrize("missing", ["name", "phone", "address", "commune"])
def test_falta_un_dato_obligatorio(api, missing):
    data = {key: value for key, value in VALID.items() if key != missing}

    response = api.post(URL, data, format="json")

    assert response.status_code == 400
    assert response.json()[missing] == ["Este campo es requerido."]
    assert Customer.objects.count() == 0


def test_dato_obligatorio_en_blanco(api):
    response = api.post(URL, {**VALID, "name": "   "}, format="json")

    assert response.status_code == 400
    assert response.json()["name"] == ["Este campo no puede estar en blanco."]


def test_comuna_fuera_de_cobertura(api):
    response = api.post(URL, {**VALID, "commune": "VILLARRICA"}, format="json")

    assert response.status_code == 400
    assert "commune" in response.json()
    assert Customer.objects.count() == 0


@pytest.mark.parametrize("written", ["9 1234 5678", "912345678", "+56 9 1234-5678", "56912345678"])
def test_celular_se_guarda_normalizado(api, written):
    response = api.post(URL, {**VALID, "phone": written}, format="json")

    assert response.status_code == 201
    assert Customer.objects.get().phone == "+56912345678"


@pytest.mark.parametrize("written", ["45 212 3456", "9 1234 567", "+56 9 1234 56789"])
def test_celular_invalido(api, written):
    response = api.post(URL, {**VALID, "phone": written}, format="json")

    assert response.status_code == 400
    assert "no es válido" in response.json()["phone"][0]
    assert Customer.objects.count() == 0


# --- Horario habitual ------------------------------------------------------


def test_cliente_con_horario_habitual_solo_en_dias_laborales(api):
    response = api.post(
        URL, {**VALID, "weekday_from": "18:00", "weekday_to": "21:00"}, format="json"
    )

    assert response.status_code == 201
    body = response.json()
    assert (body["weekday_from"], body["weekday_to"]) == ("18:00:00", "21:00:00")
    assert (body["weekend_from"], body["weekend_to"]) == (None, None)


@pytest.mark.parametrize(("start", "end"), [("21:00", "18:00"), ("18:00", "18:00")])
def test_franja_invalida(api, start, end):
    response = api.post(URL, {**VALID, "weekend_from": start, "weekend_to": end}, format="json")

    assert response.status_code == 400
    assert "franja no es válida" in response.json()["weekend_to"][0]


def test_franja_incompleta(api):
    response = api.post(URL, {**VALID, "weekday_from": "18:00"}, format="json")

    assert response.status_code == 400
    assert "weekday_to" in response.json()


def test_franja_invalida_al_editar_solo_una_hora(api, make_customer):
    from datetime import time

    customer = make_customer(weekday_from=time(18), weekday_to=time(21))

    response = api.patch(detail(customer.pk), {"weekday_from": "22:00"}, format="json")

    assert response.status_code == 400
    assert "weekday_to" in response.json()


# --- Duplicados ------------------------------------------------------------


def test_celular_ya_registrado_indica_a_quien_pertenece(api, make_customer):
    existing = make_customer(name="Juan Soto", phone="+56912345678")

    response = api.post(URL, {**VALID, "phone": "+56 9 1234-5678"}, format="json")

    assert response.status_code == 400
    body = response.json()
    assert body["phone"] == ["Este celular ya está registrado a nombre de Juan Soto."]
    assert body["duplicate_of"] == {"id": existing.pk, "name": "Juan Soto", "is_active": True}
    assert Customer.objects.count() == 1


def test_celular_de_un_cliente_desactivado_ofrece_reactivarlo(api, make_customer):
    existing = make_customer(name="Juan Soto", phone="+56912345678", is_active=False)

    response = api.post(URL, VALID, format="json")

    assert response.status_code == 400
    body = response.json()
    assert "puedes reactivarlo" in body["phone"][0]
    assert body["duplicate_of"] == {"id": existing.pk, "name": "Juan Soto", "is_active": False}


def test_editar_con_el_celular_de_otro_cliente(api, make_customer):
    make_customer(name="Juan Soto", phone="+56912345678")
    other = make_customer(name="Ana Rojas", phone="+56987654321")

    response = api.patch(detail(other.pk), {"phone": "912345678"}, format="json")

    assert response.status_code == 400
    assert response.json()["duplicate_of"]["name"] == "Juan Soto"
    other.refresh_from_db()
    assert other.phone == "+56987654321"


def test_editar_conservando_su_propio_celular(api, make_customer):
    customer = make_customer(phone="+56912345678")

    response = api.patch(detail(customer.pk), {"phone": "9 1234 5678", "name": "M. J. Pérez"}, format="json")

    assert response.status_code == 200
    assert response.json()["name"] == "M. J. Pérez"


def test_duplicado_simultaneo_lo_detecta_la_base(api, make_customer):
    """Si otro registro gana la carrera tras la validación, responde igual que un duplicado."""
    from customers import serializers

    existing = make_customer(name="Juan Soto", phone="+56912345678")
    real_filter = Customer.objects.filter

    def no_duplicates_seen(*args, **kwargs):
        # La validación no ve al otro cliente; la restricción UNIQUE sí.
        if kwargs.get("phone") == "+56912345678" and not hasattr(no_duplicates_seen, "done"):
            no_duplicates_seen.done = True
            return Customer.objects.none()
        return real_filter(*args, **kwargs)

    with mock.patch.object(serializers.Customer.objects, "filter", side_effect=no_duplicates_seen):
        response = api.post(URL, VALID, format="json")

    assert response.status_code == 400
    assert response.json()["duplicate_of"]["id"] == existing.pk


# --- Edición ---------------------------------------------------------------


def test_editar_todos_los_datos(api, make_customer):
    customer = make_customer()

    response = api.patch(
        detail(customer.pk),
        {"name": "Ana Rojas", "address": "Los Aromos 45", "commune": "PLC", "is_active": False, "location_pending": True},
        format="json",
    )

    assert response.status_code == 200
    customer.refresh_from_db()
    assert (customer.name, customer.address, customer.commune, customer.is_active) == (
        "Ana Rojas",
        "Los Aromos 45",
        "PLC",
        False,
    )


def test_put_no_esta_disponible(api, make_customer):
    customer = make_customer()
    assert api.put(detail(customer.pk), VALID, format="json").status_code == 405


# --- Búsqueda y lista ------------------------------------------------------


def test_busqueda_por_nombre_sin_tildes_ni_mayusculas(api, make_customer):
    make_customer(name="María José Pérez")
    make_customer(name="Juan Soto")

    assert names(api.get(URL, {"q": "jose"})) == ["María José Pérez"]
    assert names(api.get(URL, {"q": "PÉREZ"})) == ["María José Pérez"]


def test_busqueda_por_celular_en_otro_formato(api, make_customer):
    make_customer(name="María José Pérez", phone="+56912345678")
    make_customer(name="Juan Soto", phone="+56987654321")

    assert names(api.get(URL, {"q": "9 1234 5678"})) == ["María José Pérez"]
    assert names(api.get(URL, {"q": "+56 9 1234-5678"})) == ["María José Pérez"]


def test_busqueda_por_parte_del_celular(api, make_customer):
    make_customer(name="María José Pérez", phone="+56912345678")
    make_customer(name="Juan Soto", phone="+56987654321")

    assert names(api.get(URL, {"q": "5678"})) == ["María José Pérez"]


def test_lista_oculta_los_desactivados_salvo_que_se_pidan(api, make_customer):
    make_customer(name="Activa")
    make_customer(name="Desactivada", is_active=False)

    assert names(api.get(URL)) == ["Activa"]
    assert names(api.get(URL, {"include_inactive": "1"})) == ["Activa", "Desactivada"]


def test_detalle_de_un_cliente_desactivado(api, make_customer):
    customer = make_customer(is_active=False)
    assert api.get(detail(customer.pk)).status_code == 200


# --- Eliminación -----------------------------------------------------------


def test_eliminar_un_cliente_sin_pedidos(api, make_customer):
    customer = make_customer()

    assert api.delete(detail(customer.pk)).status_code == 204
    assert not Customer.objects.exists()


# --- Acceso ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("method", "path"),
    [("get", URL), ("post", URL), ("get", "{id}"), ("patch", "{id}"), ("delete", "{id}")],
)
def test_sin_sesion_responde_401_y_sin_autorizacion_403(
    anon_api, forbidden_api, make_customer, method, path
):
    customer = make_customer()
    url = detail(customer.pk) if path == "{id}" else path

    assert getattr(anon_api, method)(url, VALID, format="json").status_code == 401
    assert getattr(forbidden_api, method)(url, VALID, format="json").status_code == 403
    assert Customer.objects.count() == 1


def test_integrity_error_ajeno_al_celular_no_se_oculta(api):
    with (
        mock.patch("customers.serializers.CustomerSerializer.save", side_effect=IntegrityError),
        pytest.raises(IntegrityError),
    ):
        api.post(URL, {**VALID, "phone": "987654321"}, format="json")
