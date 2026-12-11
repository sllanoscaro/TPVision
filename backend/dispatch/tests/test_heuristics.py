"""Heurística de orden con matrices inventadas (sin base de datos ni red)."""

from datetime import time

from dispatch.heuristics import Stop, order_stops, window_warnings

MORNING = (time(10), time(13))
EVENING = (time(18), time(21))
LATE_MORNING = (time(11), time(14))


def stop(order_id: int, point: str, window=MORNING) -> Stop:
    return Stop(order_id=order_id, point=point, window_from=window[0], window_to=window[1])


def matrix(meters: dict[str, int]):
    """`{"OA": 500}`: de O a A hay 500 m. La matriz es simétrica salvo que se indique."""

    def dist(a, b):
        if a == b:
            return 0
        return meters.get(a + b, meters.get(b + a))

    return dist


def ids(stops) -> list[int]:
    return [item.order_id for item in stops]


def test_franja_tardía_en_una_dirección_cercana_va_después():
    near_late = stop(1, "A", EVENING)
    far_early = stop(2, "B", MORNING)
    dist = matrix({"OA": 500, "OB": 9000, "AB": 8600})

    assert ids(order_stops("O", [near_late, far_early], dist)) == [2, 1]


def test_misma_franja_sigue_siempre_al_más_cercano():
    # Desde O, C es la más cercana; desde C, A; desde A, B.
    stops = [stop(1, "A"), stop(2, "B"), stop(3, "C")]
    dist = matrix({"OA": 3000, "OB": 4000, "OC": 1000, "CA": 1500, "CB": 2500, "AB": 1200})

    assert ids(order_stops("O", stops, dist)) == [3, 1, 2]


def test_el_grupo_siguiente_parte_de_la_última_parada_del_anterior():
    stops = [stop(1, "A"), stop(2, "B", EVENING), stop(3, "C", EVENING)]
    # Desde O, C está más cerca que B, pero el grupo de la tarde parte desde A.
    dist = matrix({"OA": 1000, "OB": 5000, "OC": 2000, "AB": 300, "AC": 4000, "BC": 4500})

    assert ids(order_stops("O", stops, dist)) == [1, 2, 3]


def test_empate_por_id_del_pedido():
    stops = [stop(7, "B"), stop(3, "A")]
    dist = matrix({"OA": 1000, "OB": 1000, "AB": 50})

    assert ids(order_stops("O", stops, dist)) == [3, 7]


def test_mismo_punto_para_dos_pedidos():
    stops = [stop(5, "A"), stop(4, "A"), stop(6, "B")]
    dist = matrix({"OA": 100, "OB": 50, "AB": 80})

    assert ids(order_stops("O", stops, dist)) == [6, 4, 5]


def test_franjas_solapadas_se_ordenan_por_inicio_sin_fusionarse():
    # B (11:00-14:00) está más cerca del origen, pero A (10:00-13:00) empieza antes.
    stops = [stop(1, "A", MORNING), stop(2, "B", LATE_MORNING), stop(3, "C", MORNING)]
    dist = matrix({"OA": 3000, "OB": 100, "OC": 2000, "AB": 50, "AC": 900, "BC": 2500})

    assert ids(order_stops("O", stops, dist)) == [3, 1, 2]


def test_misma_hora_de_inicio_y_distinto_término_son_grupos_distintos():
    short = (time(10), time(12))
    stops = [stop(1, "A", MORNING), stop(2, "B", short)]
    dist = matrix({"OA": 100, "OB": 5000, "AB": 4900})

    assert ids(order_stops("O", stops, dist)) == [2, 1]


def test_distancia_desconocida_va_al_final_del_grupo():
    stops = [stop(1, "A"), stop(2, "B")]
    dist = matrix({"OB": 9000})

    assert ids(order_stops("O", stops, dist)) == [2, 1]


def test_resultado_igual_en_ejecuciones_repetidas():
    stops = [stop(i, chr(65 + i % 5), MORNING if i % 2 else EVENING) for i in range(1, 15)]
    dist = matrix({a + b: (ord(a) * 7 + ord(b) * 3) % 50 * 100 for a in "OABCDE" for b in "OABCDE"})

    first = ids(order_stops("O", stops, dist))
    for shuffled in (list(reversed(stops)), stops[5:] + stops[:5]):
        assert ids(order_stops("O", shuffled, dist)) == first


def test_sin_paradas():
    assert order_stops("O", [], matrix({})) == []


# --- Avisos de franja ----------------------------------------------------------


def test_reordenar_dentro_de_la_misma_franja_no_avisa():
    stops = [stop(1, "A"), stop(4, "D"), stop(2, "B"), stop(3, "C")]

    assert window_warnings(stops) == set()


def test_franja_tardía_antes_de_una_temprana_avisa_en_ambas():
    stops = [stop(1, "A"), stop(2, "B", EVENING), stop(3, "C", MORNING), stop(4, "D", EVENING)]

    assert window_warnings(stops) == {2, 3}


def test_varias_paradas_tempranas_después_de_una_tardía():
    stops = [stop(1, "A", EVENING), stop(2, "B"), stop(3, "C", LATE_MORNING)]

    assert window_warnings(stops) == {1, 2, 3}


def test_orden_generado_no_tiene_avisos():
    stops = [stop(1, "A", EVENING), stop(2, "B"), stop(3, "C", LATE_MORNING)]
    dist = matrix({"OA": 1, "OB": 2, "OC": 3, "AB": 4, "AC": 5, "BC": 6})

    assert window_warnings(order_stops("O", stops, dist)) == set()
