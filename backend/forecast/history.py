"""Lectura y validación del CSV con el historial de ventas previo al sistema.

Formato: UTF-8 (con o sin el BOM que agregan Excel y Google Sheets), separador
coma y encabezado `desde,hasta,bolsas,nota`. Cada fila es un período con las
bolsas vendidas entre dos fechas `AAAA-MM-DD`, ambas incluidas. La nota es
opcional. Las filas completamente vacías se ignoran.

Se valida todo el archivo antes de devolver nada: los errores se acumulan con su
número de fila (la del encabezado es la 1) y un motivo en español.
"""

import csv
import io
import re
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import pairwise

HEADER = ("desde", "hasta", "bolsas", "nota")
NOTE_MAX_LENGTH = 200

_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_BAGS = re.compile(r"\d+")

MONTHS = (
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
)  # fmt: skip


@dataclass(frozen=True)
class Period:
    row: int
    start_date: date
    end_date: date
    bags: int
    note: str = ""


class HistoryError(Exception):
    def __init__(self, errors: list[str]):
        super().__init__("\n".join(errors))
        self.errors = errors


def long_date(day: date) -> str:
    return f"{day.day} de {MONTHS[day.month - 1]} de {day.year}"


def date_range(start: date, end: date) -> str:
    """Rango en palabras: «del 8 al 31 de octubre de 2026», «del 8 de octubre al 2 de noviembre de 2026»…"""
    if start.year != end.year:
        return f"del {long_date(start)} al {long_date(end)}"
    if start.month != end.month:
        return f"del {start.day} de {MONTHS[start.month - 1]} al {long_date(end)}"
    return f"del {start.day} al {long_date(end)}"


def parse(content: bytes, today: date) -> list[Period]:
    """Períodos del archivo ordenados por fecha. Lanza `HistoryError` con todos
    los errores encontrados."""
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HistoryError(["El archivo no está en UTF-8: guárdalo como «CSV UTF-8»."]) from None

    rows = list(csv.reader(io.StringIO(text, newline="")))
    if not rows:
        raise HistoryError(["El archivo está vacío."])
    header = tuple(cell.strip().lower() for cell in rows[0])
    if header != HEADER:
        raise HistoryError([f"Fila 1: el encabezado debe ser «{','.join(HEADER)}»."])

    errors: list[str] = []
    periods: list[Period] = []
    for number, cells in enumerate(rows[1:], start=2):
        if not any(cell.strip() for cell in cells):
            continue
        period, problems = _parse_row(number, cells, today)
        errors.extend(f"Fila {number}: {problem}." for problem in problems)
        if period is not None:
            periods.append(period)

    if not periods and not errors:
        raise HistoryError(["El archivo no tiene períodos."])

    periods.sort(key=lambda p: (p.start_date, p.row))
    for previous, current in pairwise(periods):
        rows_text = f"Filas {previous.row} y {current.row}"
        if current.start_date <= previous.end_date:
            errors.append(
                f"{rows_text}: los períodos se traslapan "
                f"({date_range(previous.start_date, previous.end_date)} y "
                f"{date_range(current.start_date, current.end_date)})."
            )
        elif current.start_date > previous.end_date + timedelta(days=1):
            first, last = previous.end_date + timedelta(days=1), current.start_date - timedelta(days=1)
            missing = f"falta el {long_date(first)}" if first == last else f"faltan los días {date_range(first, last)}"
            errors.append(f"{rows_text}: entre ambos períodos {missing}.")

    if errors:
        raise HistoryError(errors)
    return periods


def _parse_row(number: int, cells: list[str], today: date) -> tuple[Period | None, list[str]]:
    cells = [cell.strip() for cell in cells]
    if len(cells) > len(HEADER):
        return None, [f"tiene {len(cells)} columnas y deben ser {len(HEADER)} (revisa las comas de la nota)"]
    if len(cells) < len(HEADER) - 1:
        return None, ["faltan columnas: deben ser desde, hasta, bolsas y nota"]
    start_text, end_text, bags_text, *rest = cells
    note = rest[0] if rest else ""

    problems: list[str] = []
    start = _date(start_text, "desde", problems)
    end = _date(end_text, "hasta", problems)
    if _BAGS.fullmatch(bags_text):
        bags = int(bags_text)
    else:
        bags = None
        problems.append(f"las bolsas deben ser un número entero mayor o igual que cero, no «{bags_text}»")
    if start and end and start > end:
        problems.append("la fecha desde es posterior a la fecha hasta")
    if end and end >= today:
        problems.append(f"la fecha hasta debe ser anterior a hoy ({long_date(today)})")
    if len(note) > NOTE_MAX_LENGTH:
        problems.append(f"la nota tiene más de {NOTE_MAX_LENGTH} caracteres")

    if problems:
        # Un período con fechas válidas igual participa en la revisión de
        # traslapes y huecos, para informar todo de una vez.
        dated = start and end and start <= end
        return (Period(number, start, end, 0) if dated else None), problems
    return Period(number, start, end, bags, note), []


def _date(text: str, column: str, problems: list[str]) -> date | None:
    if _DATE.fullmatch(text):
        try:
            return date.fromisoformat(text)
        except ValueError:
            pass
    problems.append(f"la fecha {column} «{text}» no es válida: usa el formato AAAA-MM-DD")
    return None
