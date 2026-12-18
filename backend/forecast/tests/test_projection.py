from datetime import date
from decimal import Decimal
from fractions import Fraction

import pytest

from forecast import projection as p

from .conftest import TODAY, S, chile, history

pytestmark = pytest.mark.django_db


def d(year, month, day) -> date:
    return date(year, month, day)


# --- Bolsas vendidas por día ----------------------------------------------------


def test_periodo_repartido_en_partes_iguales():
    history((d(2026, 3, 1), d(2026, 3, 10), 100))
    days = p.daily_sales(d(2026, 2, 28), d(2026, 3, 11))
    assert days[d(2026, 2, 28)] == 0 and days[d(2026, 3, 11)] == 0
    assert all(days[d(2026, 3, n)] == 10 for n in range(1, 11))


def test_reparto_no_exacto_se_conserva_sin_redondear():
    history((d(2026, 3, 1), d(2026, 3, 3), 10))
    assert p.daily_sales(d(2026, 3, 1), d(2026, 3, 1))[d(2026, 3, 1)] == Fraction(10, 3)
    assert p.total_sales(d(2026, 3, 1), d(2026, 3, 3)) == 10


def test_pedido_posterior_al_corte_cuenta(make_order):
    history((d(2026, 11, 1), d(2026, 12, 9), 0))
    make_order(13, S.DELIVERED, delivered_at=chile(d(2026, 12, 15)))
    assert p.daily_sales(d(2026, 12, 10), d(2026, 12, 20))[d(2026, 12, 15)] == 13


def test_pedido_del_dia_de_corte_no_se_suma(make_order):
    history((d(2026, 11, 1), d(2026, 12, 10), 0))
    make_order(13, S.FINALIZED, delivered_at=chile(d(2026, 12, 10)))
    assert p.total_sales(d(2026, 12, 1), d(2026, 12, 11)) == 0


def test_entregados_y_finalizados_suman_y_los_demas_no(make_order):
    when = chile(d(2026, 12, 5))
    make_order(13, S.DELIVERED, delivered_at=when)
    make_order(7, S.FINALIZED, delivered_at=when)
    for status in (S.PENDING, S.CONFIRMED, S.OUT_FOR_DELIVERY, S.RESCHEDULED, S.CANCELLED):
        make_order(100, status)
    assert p.daily_sales(d(2026, 12, 5), d(2026, 12, 5)) == {d(2026, 12, 5): 20}


def test_entrega_cerca_de_la_medianoche_cuenta_en_el_dia_de_chile(make_order):
    # 23:30 del 15 en Chile (UTC−3) es el 16 a las 02:30 en UTC.
    make_order(13, S.DELIVERED, delivered_at=chile(d(2026, 12, 15), 23, 30))
    days = p.daily_sales(d(2026, 12, 15), d(2026, 12, 16))
    assert days == {d(2026, 12, 15): 13, d(2026, 12, 16): 0}


# --- Datos disponibles para estimar -----------------------------------------------


def test_la_serie_empieza_con_el_historial():
    history((d(2026, 1, 20), d(2026, 1, 31), 10))
    assert p.series_start() == d(2026, 1, 20)


def test_sin_historial_la_serie_empieza_con_la_primera_entrega(make_order):
    assert p.series_start() is None
    make_order(5, S.DELIVERED, delivered_at=chile(d(2026, 12, 3), 23, 30))
    make_order(5, S.FINALIZED, delivered_at=chile(d(2026, 12, 8)))
    assert p.series_start() == d(2026, 12, 3)


def test_periodo_antes_del_inicio_no_tiene_datos():
    start = d(2026, 1, 20)
    assert not p.has_data(d(2025, 12, 12), d(2026, 1, 10), TODAY, start)
    assert p.has_data(start, d(2026, 2, 18), TODAY, start)


def test_periodo_que_llega_a_hoy_no_tiene_datos():
    start = d(2026, 1, 20)
    assert p.has_data(d(2026, 12, 1), d(2026, 12, 11), TODAY, start)
    assert not p.has_data(d(2026, 12, 1), TODAY, TODAY, start)
    assert not p.has_data(d(2026, 12, 1), d(2026, 12, 11), TODAY, None)


# --- Comprometido ----------------------------------------------------------------


def test_pedidos_dentro_y_fuera_de_la_ventana(make_order):
    make_order(20, S.CONFIRMED, delivery_date=d(2026, 12, 20))
    make_order(10, S.RESCHEDULED, delivery_date=d(2026, 12, 5))  # atrasado
    make_order(30, S.CONFIRMED, delivery_date=d(2027, 1, 15))  # después de la ventana
    make_order(15, S.PENDING, delivery_date=d(2026, 12, 18))
    result = p.project(TODAY)
    assert (result.window_start, result.window_end) == (TODAY, d(2027, 1, 10))
    assert (result.committed_bags, result.committed_orders) == (30, 2)


def test_el_ultimo_dia_de_la_ventana_cuenta(make_order):
    make_order(8, S.CONFIRMED, delivery_date=d(2027, 1, 10))
    make_order(9, S.CONFIRMED, delivery_date=d(2027, 1, 11))
    assert p.committed(d(2027, 1, 10)) == (8, 1)


# --- Estimado según el año anterior ------------------------------------------------

# Con hoy = 12 de diciembre de 2026:
LY = (d(2025, 12, 13), d(2026, 1, 11))  # los 30 días que empiezan 52 semanas antes
LAST_13 = (d(2026, 9, 12), d(2026, 12, 11))  # 13 semanas que terminan ayer
PREV_13 = (d(2025, 9, 13), d(2025, 12, 12))  # esas 13 semanas un año antes
LAST_6 = (d(2026, 10, 31), d(2026, 12, 11))  # 6 semanas que terminan ayer


def test_sin_crecimiento_medible():
    history((*LY, 600), (d(2026, 1, 12), d(2026, 12, 11), 0))
    basis = p.last_year_estimate(TODAY, p.series_start())
    assert (basis.start, basis.end) == LY
    assert (basis.sold, basis.estimate, basis.growth_factor) == (600, 600, None)


def test_con_crecimiento_medible():
    history((*PREV_13, 1000), (*LY, 600), (d(2026, 1, 12), d(2026, 9, 11), 0), (*LAST_13, 1100))
    basis = p.last_year_estimate(TODAY, p.series_start())
    assert basis.growth_factor == Fraction(11, 10)
    assert basis.estimate == 660


def test_factor_sin_ventas_un_anio_antes_es_1():
    history((*PREV_13, 0), (*LY, 600), (d(2026, 1, 12), d(2026, 12, 11), 400))
    basis = p.last_year_estimate(TODAY, p.series_start())
    assert (basis.estimate, basis.growth_factor) == (600, None)


def test_sin_anio_anterior():
    history((d(2025, 12, 14), d(2026, 12, 11), 1000))
    assert p.last_year_estimate(TODAY, p.series_start()) is None


# --- Estimado según el ritmo reciente ----------------------------------------------


def test_ritmo_reciente():
    history((*LAST_6, 210))
    basis = p.recent_estimate(TODAY, p.series_start())
    assert (basis.start, basis.end, basis.sold, basis.estimate) == (*LAST_6, 210, 150)


def test_menos_de_6_semanas_de_datos(make_order):
    make_order(40, S.DELIVERED, delivered_at=chile(d(2026, 11, 22)))  # hace 20 días
    assert p.recent_estimate(TODAY, p.series_start()) is None


# --- Proyección y rango -------------------------------------------------------------


@pytest.fixture
def both_criteria():
    """Año anterior: 600 bolsas (sin factor). Ritmo reciente: 210 en 6 semanas → 150."""
    history((*LY, 600), (d(2026, 1, 12), d(2026, 10, 30), 0), (*LAST_6, 210))


def test_ambos_criterios(both_criteria, make_order):
    make_order(80, S.CONFIRMED, delivery_date=d(2026, 12, 20))
    result = p.project(TODAY)
    assert result.method == "last_year"
    assert (result.projection, result.range, result.committed_bags) == (600, (150, 600), 80)


def test_el_rango_nunca_baja_del_comprometido(both_criteria, make_order):
    make_order(200, S.CONFIRMED, delivery_date=d(2026, 12, 20))
    assert p.project(TODAY).range == (200, 600)


def test_comprometido_mayor_que_el_estimado(make_order):
    history((*LAST_6, 210))
    make_order(180, S.CONFIRMED, delivery_date=d(2026, 12, 20))
    result = p.project(TODAY)
    assert (result.method, result.projection, result.range) == ("recent", 180, None)


def test_sin_datos_suficientes(make_order):
    make_order(30, S.CONFIRMED, delivery_date=d(2026, 12, 20))
    result = p.project(TODAY)
    assert (result.method, result.estimate, result.projection, result.range) == (None, None, 30, None)


def test_redondeo_comercial_en_medio():
    # 0,5 bolsas el 31 de octubre (1 bolsa en 2 días) + 3 bolsas después:
    # 3,5 en 6 semanas → 3,5 / 42 × 30 = 2,5, que se redondea a 3 (no a 2).
    history((d(2026, 10, 30), d(2026, 10, 31), 1), (d(2026, 11, 1), d(2026, 12, 11), 3))
    result = p.project(TODAY)
    assert result.recent.estimate == Fraction(5, 2)
    assert result.projection == 3


def test_round_half_up():
    assert p.round_half_up(Fraction(5, 2)) == 3
    assert p.round_half_up(Fraction(7, 2)) == 4
    assert p.round_half_up(Fraction(-5, 2)) == -3
    assert p.round_half_up(Fraction(11, 10), 2) == Decimal("1.10")
    assert p.round_half_up(Fraction(2, 3), 2) == Decimal("0.67")


# --- Comparación con el stock -----------------------------------------------------


def stock_after(make_product, make_order, *, in_warehouse: int):
    """Proyección de 600 (todo comprometido) con `in_warehouse` bolsas en bodega."""
    product = make_product(stock=in_warehouse)
    make_order(600, S.CONFIRMED, delivery_date=d(2026, 12, 20), product=product)
    return p.project(TODAY)


def test_faltan_bolsas(make_product, make_order):
    result = stock_after(make_product, make_order, in_warehouse=250)
    assert (result.projection, result.in_warehouse, result.stock_difference, result.stale_stock) == (
        600,
        250,
        350,
        False,
    )


def test_sobran_bolsas(make_product, make_order):
    result = stock_after(make_product, make_order, in_warehouse=700)
    assert (result.stock_difference, result.stale_stock) == (-100, False)


def test_stock_desactualizado(make_product, make_order, pellet):
    other = make_product(stock=100)
    make_order(40, S.DELIVERED, delivered_at=chile(d(2026, 12, 1)))  # pellet sin stock: queda en −40
    result = p.project(TODAY)
    assert result.in_warehouse == 60
    assert result.stale_stock is True
    assert other.pk != pellet.pk
