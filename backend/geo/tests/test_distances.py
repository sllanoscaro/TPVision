from decimal import Decimal

import pytest

from geo import distances, google
from geo.models import LegDistance
from geo.points import Point

from . import recorded

pytestmark = pytest.mark.django_db

ORIGIN = Point.of("-38.735912", "-72.610123")
A = Point.of("-38.740000", "-72.600000")
B = Point.of("-38.750000", "-72.590000")
C = Point.of("-38.766900", "-72.597300")


def test_primera_llamada_consulta_una_sola_matriz(fake_maps):
    table = distances.ensure([ORIGIN, A, B])

    assert len(fake_maps.matrix_calls) == 1
    assert LegDistance.objects.count() == 6  # 3 × 3 sin los pares de un punto consigo mismo
    assert table(A, B) == fake_maps.distance(A, B)
    assert table(A, A) == 0


def test_segunda_llamada_con_los_mismos_puntos_no_consulta_a_google(fake_maps):
    distances.ensure([ORIGIN, A, B])
    fake_maps.matrix_calls.clear()

    table = distances.ensure([B, A, ORIGIN, A])

    assert fake_maps.matrix_calls == []
    assert table(B, ORIGIN) == fake_maps.distance(B, ORIGIN)


def test_agregar_un_punto_consulta_solo_sus_pares(fake_maps):
    distances.ensure([ORIGIN, A, B])
    fake_maps.matrix_calls.clear()

    distances.ensure([ORIGIN, A, B, C])

    requested = {
        (o, d) for origins, destinations in fake_maps.matrix_calls for o in origins for d in destinations if o != d
    }
    assert requested == {(ORIGIN, C), (A, C), (B, C), (C, ORIGIN), (C, A), (C, B)}
    assert LegDistance.objects.count() == 12


def test_cached_no_consulta_a_google(fake_maps):
    distances.ensure([ORIGIN, A])
    fake_maps.matrix_calls.clear()

    table = distances.cached([ORIGIN, A, B])

    assert fake_maps.matrix_calls == []
    assert table(ORIGIN, A) is not None
    assert table(ORIGIN, B) is None
    assert distances.has_all([ORIGIN, A])
    assert not distances.has_all([ORIGIN, A, B])


def test_route_meters_suma_los_tramos_con_regreso(fake_maps):
    fake_maps.meters.update({(ORIGIN, A): 1000, (A, B): 2500, (B, ORIGIN): 3100})
    table = distances.ensure([ORIGIN, A, B])

    assert table.route_meters([ORIGIN, A, B, ORIGIN]) == 6600
    assert distances.cached([ORIGIN, A, C]).route_meters([ORIGIN, A, C, ORIGIN]) is None


def test_google_caído_conserva_lo_guardado(fake_maps):
    distances.ensure([ORIGIN, A])
    fake_maps.down = True

    with pytest.raises(google.MapsUnavailable):
        distances.ensure([ORIGIN, A, B])
    assert LegDistance.objects.count() == 2


def test_treinta_puntos_se_dividen_en_varios_bloques(google_http):
    points = [Point.of(Decimal("-38.700") - Decimal(i) / 1000, "-72.600") for i in range(30)]
    # 30 destinos → bloques de 20 y 10 orígenes (600 y 300 elementos).
    google_http.queue(
        recorded.matrix([(o, d, 100 * (o + d)) for o in range(20) for d in range(30)]),
        recorded.matrix([(o, d, 100 * (o + 20 + d)) for o in range(10) for d in range(30)]),
    )

    table = distances.ensure(points)

    assert len(google_http.requests) == 2
    assert LegDistance.objects.count() == 30 * 29
    assert table.route_meters(sorted(points)) is not None
