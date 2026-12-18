from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from rest_framework import status, viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from .models import Product
from .serializers import DUPLICATE_PRODUCT, ProductSerializer

USED_IN_ORDERS = (
    "Este producto tiene pedidos o movimientos de stock y no se puede eliminar. Puedes desactivarlo."
)


def truthy(value: str | None) -> bool:
    return (value or "").strip().lower() in {"1", "true", "si", "sí"}


class ProductViewSet(viewsets.ModelViewSet):
    """`/api/products/`. Con `?active=1` entrega solo los activos (formulario de pedidos)."""

    serializer_class = ProductSerializer
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        queryset = Product.objects.all()
        if self.action == "list" and truthy(self.request.query_params.get("active")):
            queryset = queryset.filter(is_active=True)
        return queryset

    def perform_create(self, serializer):
        self._save(serializer)

    def perform_update(self, serializer):
        self._save(serializer)

    def _save(self, serializer):
        try:
            # La restricción UNIQUE cubre dos registros simultáneos del mismo producto.
            with transaction.atomic():
                serializer.save()
        except IntegrityError as error:
            if "product_brand_weight_unique" not in str(error):
                raise
            raise ValidationError({"brand": [DUPLICATE_PRODUCT]}) from None

    def destroy(self, request, *args, **kwargs):
        product = self.get_object()
        try:
            product.delete()
        except ProtectedError:
            return Response(
                {"detail": USED_IN_ORDERS, "code": "used_in_orders"}, status=status.HTTP_409_CONFLICT
            )
        return Response(status=status.HTTP_204_NO_CONTENT)
