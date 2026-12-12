from datetime import date

import pytest

from forecast import history

TODAY = date(2026, 12, 12)
HEADER = "desde,hasta,bolsas,nota\n"


def parse(body: str, *, bom: bool = False, header: str = HEADER):
    content = (header + body).encode("utf-8")
    return history.parse(b"\xef\xbb\xbf" + content if bom else content, TODAY)


def errors_of(body: str, **kwargs) -> list[str]:
    with pytest.raises(history.HistoryError) as exc:
        parse(body, **kwargs)
    return exc.value.errors


def test_lee_un_archivo_valido_con_bom_y_ordena_los_periodos():
    periods = parse(
        "2026-02-01,2026-02-28,300,Lote 3\n2026-01-20,2026-01-31,1368,\n\n,,,\n",
        bom=True,
    )
    assert [(p.start_date, p.end_date, p.bags, p.note) for p in periods] == [
        (date(2026, 1, 20), date(2026, 1, 31), 1368, ""),
        (date(2026, 2, 1), date(2026, 2, 28), 300, "Lote 3"),
    ]


def test_la_nota_es_opcional_y_tolera_espacios():
    (period,) = parse(" 2026-01-20 , 2026-01-31 , 12 \n")
    assert (period.bags, period.note) == (12, "")


def test_periodo_sin_ventas():
    (period,) = parse("2026-07-01,2026-07-15,0,Sin ventas\n")
    assert period.bags == 0


def test_encabezado_incorrecto():
    assert errors_of("2026-01-20,2026-01-31,10\n", header="inicio,fin,bolsas\n") == [
        "Fila 1: el encabezado debe ser «desde,hasta,bolsas,nota»."
    ]


def test_archivo_vacio_o_sin_periodos():
    with pytest.raises(history.HistoryError, match="vacío"):
        history.parse(b"", TODAY)
    assert errors_of("") == ["El archivo no tiene períodos."]


def test_archivo_que_no_esta_en_utf8():
    with pytest.raises(history.HistoryError, match="UTF-8"):
        history.parse((HEADER + "2026-01-20,2026-01-31,10,Añil\n").encode("latin-1"), TODAY)


def test_filas_invalidas_se_informan_todas_a_la_vez():
    errors = errors_of('2026-01-20,2026-01-31,10,\n2026-02-01,2026-02-10,"12,5",\n2026-02-20,2026-02-11,5,\n')
    assert errors == [
        "Fila 3: las bolsas deben ser un número entero mayor o igual que cero, no «12,5».",
        "Fila 4: la fecha desde es posterior a la fecha hasta.",
    ]


@pytest.mark.parametrize(
    ("row", "error"),
    [
        ("20-01-2026,2026-01-31,10,", "Fila 2: la fecha desde «20-01-2026» no es válida: usa el formato AAAA-MM-DD."),
        ("2026-01-20,2026-02-30,10,", "Fila 2: la fecha hasta «2026-02-30» no es válida: usa el formato AAAA-MM-DD."),
        ("2026-01-20,2026-01-31,-3,", "Fila 2: las bolsas deben ser un número entero mayor o igual que cero, no «-3»."),
        ("2026-01-20,2026-01-31,,", "Fila 2: las bolsas deben ser un número entero mayor o igual que cero, no «»."),
        ("2026-12-01,2026-12-12,10,", "Fila 2: la fecha hasta debe ser anterior a hoy (12 de diciembre de 2026)."),
        ("2026-01-20,2026-01-31,10,a,b", "Fila 2: tiene 5 columnas y deben ser 4 (revisa las comas de la nota)."),
        ("2026-01-20,2026-01-31", "Fila 2: faltan columnas: deben ser desde, hasta, bolsas y nota."),
    ],
)
def test_motivos_de_rechazo_de_una_fila(row, error):
    assert errors_of(row + "\n") == [error]


def test_la_fecha_hasta_puede_ser_ayer():
    (period,) = parse("2026-12-01,2026-12-11,10,\n")
    assert period.end_date == date(2026, 12, 11)


def test_periodos_traslapados():
    errors = errors_of("2026-02-01,2026-02-14,10,\n2026-02-10,2026-02-28,10,\n")
    assert errors == [
        "Filas 2 y 3: los períodos se traslapan (del 1 al 14 de febrero de 2026 y del 10 al 28 de febrero de 2026)."
    ]


def test_hueco_entre_periodos():
    errors = errors_of("2026-09-01,2026-10-07,10,\n2026-11-01,2026-11-30,10,\n")
    assert errors == ["Filas 2 y 3: entre ambos períodos faltan los días del 8 al 31 de octubre de 2026."]


def test_hueco_de_un_dia_y_entre_meses():
    errors = errors_of("2026-01-01,2026-01-30,10,\n2026-02-01,2026-02-27,10,\n2026-03-05,2026-03-10,10,\n")
    assert errors == [
        "Filas 2 y 3: entre ambos períodos falta el 31 de enero de 2026.",
        "Filas 3 y 4: entre ambos períodos faltan los días del 28 de febrero al 4 de marzo de 2026.",
    ]


def test_se_revisan_traslapes_aunque_haya_otros_errores():
    errors = errors_of("2026-02-01,2026-02-14,x,\n2026-02-10,2026-02-28,10,\n")
    assert len(errors) == 2
    assert errors[1].startswith("Filas 2 y 3: los períodos se traslapan")


def test_rango_de_fechas_entre_anios():
    assert (
        history.date_range(date(2025, 12, 13), date(2026, 1, 11))
        == "del 13 de diciembre de 2025 al 11 de enero de 2026"
    )
