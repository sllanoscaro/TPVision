from django.db import models
from django.db.models import F, Q


class SalesHistoryPeriod(models.Model):
    """Bolsas vendidas entre dos fechas (ambas incluidas), antes del sistema.

    Solo guarda totales: ni clientes ni ventas individuales. La tabla se
    reemplaza completa con `manage.py import_sales_history`, que además valida
    que los períodos sean contiguos y no se traslapen.
    """

    start_date = models.DateField("desde")
    end_date = models.DateField("hasta")
    bags = models.IntegerField("bolsas")
    note = models.CharField("nota", max_length=200, blank=True)

    class Meta:
        ordering = ["start_date"]
        constraints = [
            models.CheckConstraint(condition=Q(bags__gte=0), name="history_bags_not_negative"),
            models.CheckConstraint(condition=Q(start_date__lte=F("end_date")), name="history_dates_ordered"),
        ]

    @property
    def days(self) -> int:
        return (self.end_date - self.start_date).days + 1

    def __str__(self) -> str:
        return f"{self.start_date} – {self.end_date}: {self.bags} bolsas"
