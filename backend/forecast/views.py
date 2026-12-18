from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from .projection import Basis, Projection, project, round_half_up


def _basis(basis: Basis | None, *, with_factor: bool) -> dict | None:
    if basis is None:
        return None
    data = {
        "bags": round_half_up(basis.estimate),
        "sold": round_half_up(basis.sold),
        "from": basis.start.isoformat(),
        "to": basis.end.isoformat(),
    }
    if with_factor:
        factor = basis.growth_factor
        data["growth_factor"] = None if factor is None else float(round_half_up(factor, 2))
    return data


def forecast_data(result: Projection) -> dict:
    """Solo cifras: el frontend arma los textos."""
    low_high = result.range
    return {
        "window": {"from": result.window_start.isoformat(), "to": result.window_end.isoformat()},
        "projection": result.projection,
        "range": None if low_high is None else {"low": low_high[0], "high": low_high[1]},
        "committed": {"bags": result.committed_bags, "orders": result.committed_orders},
        "estimate": (
            None if result.estimate is None else {"bags": round_half_up(result.estimate), "method": result.method}
        ),
        "last_year": _basis(result.last_year, with_factor=True),
        "recent": _basis(result.recent, with_factor=False),
        "stock": {
            "in_warehouse": result.in_warehouse,
            "difference": result.stock_difference,
            "stale": result.stale_stock,
        },
    }


class ForecastView(APIView):
    """`GET /api/forecast/`: proyección de las bolsas de los próximos 30 días,
    con su desglose, los criterios usados y la comparación con el stock."""

    def get(self, request):
        return Response(forecast_data(project(timezone.localdate())))
