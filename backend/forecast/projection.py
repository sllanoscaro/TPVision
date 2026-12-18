"""Proyección de las bolsas que se venderán en los próximos 30 días.

Es un cálculo por niveles, determinista y explicable (sin modelos estadísticos,
que necesitarían al menos dos temporadas de datos):

1. **Serie diaria.** Hasta la fecha de corte (la última del historial), cada
   período del historial aporta `bolsas / días` a cada uno de sus días. Después,
   cuentan las bolsas de los pedidos Entregados y Finalizados según el día real
   de entrega, en hora de Chile. Sin historial, cuentan todos esos pedidos.
2. **Comprometido:** bolsas de los pedidos Confirmados y Reprogramados con fecha
   de entrega hasta el último día de la ventana, incluidos los atrasados.
3. **Estimado:** lo vendido en los mismos 30 días de hace 52 semanas, por el
   factor de crecimiento (últimas 13 semanas contra las mismas un año antes); si
   no hay año anterior, el promedio diario de las últimas 6 semanas por 30.
4. **Proyección** = máx(estimado, comprometido). Si existen ambos estimados, se
   informan como rango.

Se calcula con fracciones exactas y solo se redondean las cifras informadas, con
redondeo comercial (2,5 → 3). `project()` es el único punto de entrada: se puede
reemplazar por otro método sin cambiar la API.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db.models import Count, Min, Sum
from django.db.models.functions import TruncDate

from inventory import stock
from orders.models import Order, OrderLine, OrderStatus

from .models import SalesHistoryPeriod

WINDOW_DAYS = 30
# 52 semanas: compara los mismos días de la semana y evita el 29 de febrero.
LAST_YEAR_OFFSET = 364
RECENT_DAYS = 42  # 6 semanas
GROWTH_DAYS = 91  # 13 semanas

SALE_STATUSES = (OrderStatus.DELIVERED, OrderStatus.FINALIZED)
COMMITTED_STATUSES = tuple(stock.COMMITTED_STATUSES)

ONE_DAY = timedelta(days=1)


def round_half_up(value: Fraction | int, places: int = 0) -> int | Decimal:
    exact = Decimal(value.numerator) / Decimal(value.denominator) if isinstance(value, Fraction) else Decimal(value)
    rounded = exact.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    return int(rounded) if places == 0 else rounded


# --- Serie de ventas ------------------------------------------------------------


def _local_tz() -> ZoneInfo:
    return ZoneInfo(settings.TIME_ZONE)


def _sale_lines():
    return OrderLine.objects.filter(order__status__in=SALE_STATUSES, order__delivered_at__isnull=False)


def history_cutoff() -> date | None:
    """Última fecha del historial: desde el día siguiente cuentan los pedidos."""
    return SalesHistoryPeriod.objects.order_by("-end_date").values_list("end_date", flat=True).first()


def series_start() -> date | None:
    """Primera fecha del historial o, sin historial, día de la primera entrega."""
    first = SalesHistoryPeriod.objects.order_by("start_date").values_list("start_date", flat=True).first()
    if first is not None:
        return first
    delivered = Order.objects.filter(status__in=SALE_STATUSES).aggregate(first=Min("delivered_at"))["first"]
    return delivered.astimezone(_local_tz()).date() if delivered else None


def daily_sales(start: date, end: date) -> dict[date, Fraction]:
    """Bolsas vendidas cada día entre `start` y `end` (incluidos), con ceros."""
    days: dict[date, Fraction] = {}
    day = start
    while day <= end:
        days[day] = Fraction(0)
        day += ONE_DAY

    cutoff = history_cutoff()
    if cutoff is not None:
        periods = SalesHistoryPeriod.objects.filter(start_date__lte=end, end_date__gte=start)
        for period in periods:
            per_day = Fraction(period.bags, period.days)
            day = max(period.start_date, start)
            while day <= min(period.end_date, end):
                days[day] += per_day
                day += ONE_DAY

    first_order_day = start if cutoff is None else max(start, cutoff + ONE_DAY)
    if first_order_day <= end:
        rows = (
            _sale_lines()
            .annotate(day=TruncDate("order__delivered_at", tzinfo=_local_tz()))
            .filter(day__gte=first_order_day, day__lte=end)
            .values("day")
            .annotate(bags=Sum("quantity"))
            .order_by()
        )
        for row in rows:
            days[row["day"]] += row["bags"]
    return days


def total_sales(start: date, end: date) -> Fraction:
    return sum(daily_sales(start, end).values(), Fraction(0))


def has_data(start: date, end: date, today: date, first: date | None) -> bool:
    """Un período tiene datos si todos sus días son anteriores a hoy y no
    anteriores al inicio de la serie (`first`)."""
    return first is not None and start >= first and end < today


# --- Proyección -----------------------------------------------------------------


@dataclass(frozen=True)
class Basis:
    """Un estimado y el período en que se basa."""

    start: date
    end: date
    sold: Fraction
    estimate: Fraction
    growth_factor: Fraction | None = None


@dataclass(frozen=True)
class Projection:
    window_start: date
    window_end: date
    committed_bags: int
    committed_orders: int
    last_year: Basis | None
    recent: Basis | None
    in_warehouse: int
    stale_stock: bool

    @property
    def method(self) -> str | None:
        if self.last_year is not None:
            return "last_year"
        if self.recent is not None:
            return "recent"
        return None

    @property
    def estimate(self) -> Fraction | None:
        basis = self.last_year or self.recent
        return basis.estimate if basis else None

    @property
    def projection(self) -> int:
        if self.estimate is None:
            return self.committed_bags
        return round_half_up(max(self.estimate, Fraction(self.committed_bags)))

    @property
    def range(self) -> tuple[int, int] | None:
        if self.last_year is None or self.recent is None:
            return None
        low, high = sorted((self.last_year.estimate, self.recent.estimate))
        floor = Fraction(self.committed_bags)
        return round_half_up(max(low, floor)), round_half_up(max(high, floor))

    @property
    def stock_difference(self) -> int:
        """Positivo: faltan bolsas; negativo: sobran."""
        return self.projection - self.in_warehouse


def committed(window_end: date) -> tuple[int, int]:
    """Bolsas y cantidad de pedidos Confirmados y Reprogramados con entrega hasta
    `window_end`, incluidos los atrasados."""
    orders = Order.objects.filter(status__in=COMMITTED_STATUSES, delivery_date__lte=window_end)
    totals = OrderLine.objects.filter(order__in=orders).aggregate(
        bags=Sum("quantity"), orders=Count("order", distinct=True)
    )
    return totals["bags"] or 0, totals["orders"]


def last_year_estimate(today: date, first: date | None) -> Basis | None:
    start = today - timedelta(days=LAST_YEAR_OFFSET)
    end = start + timedelta(days=WINDOW_DAYS - 1)
    if not has_data(start, end, today, first):
        return None
    sold = total_sales(start, end)
    factor = growth_factor(today, first)
    return Basis(start, end, sold, sold * (factor or 1), factor)


def growth_factor(today: date, first: date | None) -> Fraction | None:
    """Ventas de las 13 semanas que terminan ayer sobre las mismas 13 semanas un
    año antes. `None` si no se puede medir (la proyección usa factor 1)."""
    end = today - ONE_DAY
    start = today - timedelta(days=GROWTH_DAYS)
    offset = timedelta(days=LAST_YEAR_OFFSET)
    if not (has_data(start, end, today, first) and has_data(start - offset, end - offset, today, first)):
        return None
    before = total_sales(start - offset, end - offset)
    if before <= 0:
        return None
    return total_sales(start, end) / before


def recent_estimate(today: date, first: date | None) -> Basis | None:
    start = today - timedelta(days=RECENT_DAYS)
    end = today - ONE_DAY
    if not has_data(start, end, today, first):
        return None
    sold = total_sales(start, end)
    return Basis(start, end, sold, sold / RECENT_DAYS * WINDOW_DAYS)


def warehouse() -> tuple[int, bool]:
    """Bolsas en bodega de todos los productos y si el stock está desactualizado
    (algún producto con bolsas en bodega negativas)."""
    levels = stock.levels().values()
    return sum(level.in_warehouse for level in levels), any(level.in_warehouse < 0 for level in levels)


def project(today: date) -> Projection:
    window_end = today + timedelta(days=WINDOW_DAYS - 1)
    first = series_start()
    bags, orders = committed(window_end)
    in_warehouse, stale = warehouse()
    return Projection(
        window_start=today,
        window_end=window_end,
        committed_bags=bags,
        committed_orders=orders,
        last_year=last_year_estimate(today, first),
        recent=recent_estimate(today, first),
        in_warehouse=in_warehouse,
        stale_stock=stale,
    )
