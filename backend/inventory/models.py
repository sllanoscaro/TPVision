"""Movimientos de stock: cargamentos y ajustes por conteo.

No se editan ni se eliminan: un movimiento mal ingresado se anula (`voided_at`)
y se vuelve a registrar. El stock no se guarda: se calcula en `inventory.stock`.
"""

from django.db import models
from django.db.models import F, Q

from products.models import Product


class ImmutableMovementError(Exception):
    pass


class Movement(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    # Anulado: deja de sumar al stock y se sigue mostrando. Es definitivo.
    voided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        abstract = True

    def delete(self, *args, **kwargs):
        raise ImmutableMovementError("Los movimientos de stock no se eliminan: se anulan.")


class Shipment(Movement):
    """Cargamento recibido en bodega."""

    arrival_date = models.DateField("fecha de llegada")

    class Meta:
        ordering = ["-arrival_date", "-created_at", "-id"]

    def __str__(self) -> str:
        return f"Cargamento #{self.pk}"


class ShipmentLine(models.Model):
    shipment = models.ForeignKey(Shipment, on_delete=models.CASCADE, related_name="lines")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="shipment_lines")
    quantity = models.IntegerField("cantidad de bolsas")

    class Meta:
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(condition=Q(quantity__gt=0), name="shipment_line_quantity_positive"),
            models.UniqueConstraint(fields=["shipment", "product"], name="shipment_line_product_unique"),
        ]

    def delete(self, *args, **kwargs):
        raise ImmutableMovementError("Los movimientos de stock no se eliminan: se anulan.")


class StockAdjustment(Movement):
    """Ajuste por conteo: lo contado en bodega contra lo que esperaba el sistema."""

    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="stock_adjustments")
    counted = models.IntegerField("bolsas contadas")
    # Valor en bodega con el que se calculó la diferencia.
    expected = models.IntegerField("bolsas esperadas")
    difference = models.IntegerField("diferencia")
    note = models.CharField("nota", max_length=200, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(condition=Q(counted__gte=0), name="adjustment_counted_not_negative"),
            models.CheckConstraint(condition=~Q(difference=0), name="adjustment_difference_not_zero"),
            models.CheckConstraint(
                condition=Q(difference=F("counted") - F("expected")),
                name="adjustment_difference_consistent",
            ),
        ]

    def __str__(self) -> str:
        return f"Ajuste #{self.pk}"
