"""Carga el historial de ventas previo al sistema desde un CSV.

Uso (dentro del contenedor del backend):

    uv run python manage.py import_sales_history /app/data/historial.csv --dry-run
    uv run python manage.py import_sales_history /app/data/historial.csv

El formato está en `forecast/history.py`. Una carga exitosa reemplaza todo el
historial; si el archivo tiene algún error, no se toca nada.
"""

from collections import defaultdict
from datetime import timedelta
from fractions import Fraction
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from forecast import history
from forecast.models import SalesHistoryPeriod
from forecast.projection import round_half_up


def thousands(value: int) -> str:
    return f"{value:,}".replace(",", ".")


class Command(BaseCommand):
    help = (
        "Reemplaza el historial de ventas previo al sistema con el de un CSV "
        "(desde,hasta,bolsas,nota). Con --dry-run solo valida y muestra un resumen por mes."
    )

    def add_arguments(self, parser):
        parser.add_argument("archivo", help="Ruta del CSV, p. ej. /app/data/historial.csv")
        parser.add_argument("--dry-run", action="store_true", help="Valida y resume sin guardar.")

    def handle(self, *args, archivo: str, dry_run: bool, **options):
        path = Path(archivo)
        try:
            content = path.read_bytes()
        except OSError as exc:
            raise CommandError(f"No se pudo leer {archivo}: {exc.strerror or exc}.") from exc

        try:
            periods = history.parse(content, timezone.localdate())
        except history.HistoryError as exc:
            listed = "\n".join(f"  - {error}" for error in exc.errors)
            raise CommandError(f"El historial no se cargó: el archivo tiene errores.\n{listed}") from exc

        total = sum(p.bags for p in periods)
        span = history.date_range(periods[0].start_date, periods[-1].end_date)
        summary = f"{len(periods)} períodos, {thousands(total)} bolsas, {span}."

        if dry_run:
            self.stdout.write(f"Revisión sin guardar: {summary}")
            self.stdout.write("Bolsas por mes (cada período repartido en partes iguales entre sus días):")
            for (year, month), bags in sorted(_by_month(periods).items()):
                label = f"{history.MONTHS[month - 1]} {year}"
                self.stdout.write(f"  {label:<16} {thousands(round_half_up(bags)):>8}")
            self.stdout.write("No se guardó nada. Ejecuta el comando sin --dry-run para cargarlo.")
            return

        with transaction.atomic():
            SalesHistoryPeriod.objects.all().delete()
            SalesHistoryPeriod.objects.bulk_create(
                SalesHistoryPeriod(start_date=p.start_date, end_date=p.end_date, bags=p.bags, note=p.note)
                for p in periods
            )
        self.stdout.write(self.style.SUCCESS(f"Historial cargado: {summary}"))


def _by_month(periods: list[history.Period]) -> dict[tuple[int, int], Fraction]:
    months: dict[tuple[int, int], Fraction] = defaultdict(Fraction)
    for period in periods:
        days = (period.end_date - period.start_date).days + 1
        per_day = Fraction(period.bags, days)
        day = period.start_date
        while day <= period.end_date:
            months[(day.year, day.month)] += per_day
            day += timedelta(days=1)
    return months
