from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower, Trim


class Product(models.Model):
    """Tipo de bolsa de pellet que vende el negocio."""

    brand = models.CharField("marca", max_length=80)
    weight_kg = models.DecimalField("peso por bolsa (kg)", max_digits=5, decimal_places=2)
    # Pesos chilenos: enteros, el CLP no usa decimales.
    unit_price = models.IntegerField("precio por bolsa")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = [Lower("brand"), "weight_kg", "id"]
        constraints = [
            models.CheckConstraint(condition=Q(unit_price__gt=0), name="product_price_positive"),
            models.CheckConstraint(condition=Q(weight_kg__gt=0), name="product_weight_positive"),
            # "pellet sur " y "Pellet Sur" del mismo peso son el mismo producto.
            models.UniqueConstraint(
                Lower(Trim("brand")), "weight_kg", name="product_brand_weight_unique"
            ),
        ]

    def __str__(self) -> str:
        return self.label

    @property
    def label(self) -> str:
        weight = f"{self.weight_kg.normalize():f}".replace(".", ",")
        return f"{self.brand} {weight} kg"
