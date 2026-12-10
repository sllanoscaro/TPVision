from decimal import Decimal

from django.db.models import Value
from django.db.models.functions import Lower, Trim
from rest_framework import serializers

from .models import Product

DUPLICATE_PRODUCT = "Ese producto ya existe: hay otro con la misma marca y el mismo peso."


def same_product(brand: str, weight_kg: Decimal, exclude_pk: int | None = None):
    """Productos con la misma marca (sin mayúsculas ni espacios extremos) y peso."""
    queryset = Product.objects.annotate(brand_key=Lower(Trim("brand"))).filter(
        brand_key=Lower(Trim(Value(brand))), weight_kg=weight_kg
    )
    if exclude_pk is not None:
        queryset = queryset.exclude(pk=exclude_pk)
    return queryset


class ProductSerializer(serializers.ModelSerializer):
    weight_kg = serializers.DecimalField(
        max_digits=5,
        decimal_places=2,
        min_value=Decimal("0.01"),
        coerce_to_string=False,
        error_messages={
            "min_value": "El peso debe ser mayor que cero.",
            "invalid": "Ingresa el peso en kilogramos, por ejemplo 15 o 15,5.",
            "max_decimal_places": "El peso admite hasta dos decimales.",
            "max_digits": "El peso es demasiado grande.",
            "max_whole_digits": "El peso es demasiado grande.",
        },
    )
    unit_price = serializers.IntegerField(
        min_value=1,
        max_value=10_000_000,
        error_messages={
            "min_value": "El precio debe ser mayor que cero.",
            "max_value": "El precio es demasiado alto.",
            "invalid": "El precio debe ser un número entero de pesos, sin decimales.",
        },
    )
    label = serializers.CharField(read_only=True)

    class Meta:
        model = Product
        fields = [
            "id",
            "brand",
            "weight_kg",
            "unit_price",
            "label",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]
        # La unicidad marca–peso se valida en validate() con un mensaje propio.
        validators = []

    def validate(self, attrs):
        brand = attrs.get("brand", getattr(self.instance, "brand", ""))
        weight = attrs.get("weight_kg", getattr(self.instance, "weight_kg", None))
        if weight is not None and same_product(brand, weight, getattr(self.instance, "pk", None)).exists():
            raise serializers.ValidationError({"brand": [DUPLICATE_PRODUCT]}, code="duplicate_product")
        return attrs
