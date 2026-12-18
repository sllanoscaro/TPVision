from datetime import date

import pytest
from django.db import IntegrityError, transaction

from forecast.models import SalesHistoryPeriod

pytestmark = pytest.mark.django_db


def reject(**fields):
    with pytest.raises(IntegrityError), transaction.atomic():
        SalesHistoryPeriod.objects.create(**fields)


def test_la_base_rechaza_bolsas_negativas():
    reject(start_date=date(2026, 3, 1), end_date=date(2026, 3, 10), bags=-1)


def test_la_base_rechaza_un_periodo_con_las_fechas_invertidas():
    reject(start_date=date(2026, 3, 10), end_date=date(2026, 3, 1), bags=10)


def test_acepta_un_dia_sin_ventas():
    period = SalesHistoryPeriod.objects.create(start_date=date(2026, 3, 1), end_date=date(2026, 3, 1), bags=0)
    assert period.days == 1
