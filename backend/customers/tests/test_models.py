from datetime import time

import pytest
from django.db import IntegrityError, transaction

from customers.models import Customer

pytestmark = pytest.mark.django_db


def test_guarda_el_nombre_normalizado_para_buscar(make_customer):
    customer = make_customer(name="María José Pérez")
    assert customer.name_search == "maria jose perez"

    customer.name = "José Ñancupil"
    customer.save(update_fields=["name"])
    customer.refresh_from_db()
    assert customer.name_search == "jose nancupil"


def test_la_base_rechaza_celulares_duplicados(make_customer):
    make_customer(phone="+56912345678")
    with pytest.raises(IntegrityError), transaction.atomic():
        make_customer(phone="+56912345678", name="Otra persona")


def test_la_base_rechaza_el_duplicado_aunque_el_cliente_este_desactivado(make_customer):
    make_customer(phone="+56912345678", is_active=False)
    with pytest.raises(IntegrityError), transaction.atomic():
        make_customer(phone="+56912345678")


@pytest.mark.parametrize("prefix", ["weekday", "weekend"])
@pytest.mark.parametrize(
    ("start", "end"),
    [
        (time(21), time(18)),  # inicio posterior al término
        (time(18), time(18)),  # inicio igual al término
        (time(18), None),  # franja incompleta
        (None, time(21)),
    ],
)
def test_la_base_rechaza_franjas_invalidas(make_customer, prefix, start, end):
    with pytest.raises(IntegrityError), transaction.atomic():
        make_customer(**{f"{prefix}_from": start, f"{prefix}_to": end})


def test_la_base_acepta_franjas_validas_o_vacias(make_customer):
    customer = make_customer(weekday_from=time(18), weekday_to=time(21))
    assert customer.weekend_from is None and customer.weekend_to is None
    assert Customer.objects.count() == 1


def test_la_base_rechaza_comunas_sin_cobertura(make_customer):
    with pytest.raises(IntegrityError), transaction.atomic():
        make_customer(commune="VILLARRICA")
