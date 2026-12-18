from datetime import date, timedelta
from pathlib import Path
from unittest import mock

import pytest
from django.core.management import CommandError, call_command

from forecast.models import SalesHistoryPeriod

pytestmark = pytest.mark.django_db

TODAY = date(2026, 12, 12)
HEADER = "desde,hasta,bolsas,nota\n"


@pytest.fixture(autouse=True)
def today():
    with mock.patch("django.utils.timezone.localdate", return_value=TODAY):
        yield


def write(tmp_path: Path, rows: list[tuple[date, date, int]], name="historial.csv") -> str:
    path = tmp_path / name
    path.write_text(HEADER + "".join(f"{a},{b},{bags},\n" for a, b, bags in rows), encoding="utf-8")
    return str(path)


def fourteen_periods() -> list[tuple[date, date, int]]:
    """14 períodos contiguos del 20 de enero al 9 de diciembre de 2026 que suman 6.800 bolsas."""
    starts = (
        [date(2026, 1, 20)] + [date(2026, month, 1) for month in range(2, 13)] + [date(2026, 12, 5), date(2026, 12, 8)]
    )
    starts = sorted(set(starts))[:14]
    rows = []
    for i, start in enumerate(starts):
        end = starts[i + 1] - timedelta(days=1) if i + 1 < len(starts) else date(2026, 12, 9)
        rows.append((start, end, 500))
    rows[-1] = (rows[-1][0], rows[-1][1], 6800 - 500 * 13)
    return rows


def run(*args) -> str:
    from io import StringIO

    out = StringIO()
    call_command("import_sales_history", *args, stdout=out)
    return out.getvalue()


def stored():
    return list(SalesHistoryPeriod.objects.values_list("start_date", "end_date", "bags"))


def test_carga_exitosa(tmp_path):
    rows = fourteen_periods()
    output = run(write(tmp_path, rows))
    assert stored() == rows
    assert "Historial cargado: 14 períodos, 6.800 bolsas, del 20 de enero al 9 de diciembre de 2026." in output


def test_nueva_carga_reemplaza_el_historial(tmp_path):
    run(write(tmp_path, fourteen_periods()))
    rows = [(date(2026, 3, 1), date(2026, 3, 10), 100)]
    run(write(tmp_path, rows, "otro.csv"))
    assert stored() == rows


def test_dry_run_no_guarda_y_resume_por_mes(tmp_path):
    rows = [(date(2026, 1, 20), date(2026, 2, 8), 200), (date(2026, 2, 9), date(2026, 2, 28), 5)]
    output = run(write(tmp_path, rows), "--dry-run")
    assert stored() == []
    assert "Revisión sin guardar: 2 períodos, 205 bolsas" in output
    # 200 bolsas en 20 días: 12 días de enero (120) y 8 de febrero (80 + 5).
    assert "enero 2026" in output and "120" in output
    assert "febrero 2026" in output and "85" in output
    assert "No se guardó nada" in output


def test_carga_fallida_conserva_el_historial_anterior(tmp_path):
    rows = [(date(2026, 3, 1), date(2026, 3, 10), 100)]
    run(write(tmp_path, rows))
    bad = tmp_path / "malo.csv"
    bad.write_text(HEADER + '2026-02-01,2026-02-14,"12,5",\n2026-02-20,2026-02-11,5,\n', encoding="utf-8")
    with pytest.raises(CommandError) as exc:
        run(str(bad))
    message = str(exc.value)
    assert "El historial no se cargó" in message
    assert "Fila 2: las bolsas" in message and "Fila 3: la fecha desde es posterior" in message
    assert stored() == rows


def test_archivo_inexistente(tmp_path):
    with pytest.raises(CommandError, match="No se pudo leer"):
        run(str(tmp_path / "no-existe.csv"))
