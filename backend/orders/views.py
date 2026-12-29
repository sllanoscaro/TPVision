from datetime import date

from django.db.models import Exists, F, OuterRef
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from . import services
from .models import DeliverySettings, Order, OrderLine, OrderSource, OrderStatus
from .serializers import (
    DeliveryFeeSerializer,
    OrderDetailSerializer,
    OrderSerializer,
    OrderWriteSerializer,
    PaymentSerializer,
    TransitionSerializer,
)


ORDERING = (F("delivery_date").asc(nulls_last=True), "-created_at", "-id")
LOCATION_OPTIONS = ("location_token", "location_pending", "update_customer_address")


def parse_date(params, name: str) -> date | None:
    value = params.get(name, "").strip()
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValidationError({name: ["Usa una fecha con el formato AAAA-MM-DD."]}) from None


def parse_statuses(value: str) -> list[str]:
    statuses = [item.strip() for item in value.split(",") if item.strip()]
    unknown = [item for item in statuses if item not in OrderStatus.values]
    if unknown:
        raise ValidationError({"status": [f"Estado desconocido: «{', '.join(unknown)}»."]})
    return statuses


def validate(serializer):
    """Valida y deja los errores de `lines` en dos formas estables para el frontend:
    una lista de mensajes generales, o un objeto con los errores de cada línea
    por su posición (`{"0": {"quantity": [...]}}`)."""
    if serializer.is_valid():
        return serializer.validated_data
    errors = dict(serializer.errors)
    lines = errors.get("lines")
    if isinstance(lines, dict) and set(lines) == {"non_field_errors"}:
        errors["lines"] = lines["non_field_errors"]
    raise ValidationError(errors)


class OrderViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """`/api/orders/`. Los pedidos no se eliminan (sin DELETE): se cancelan.

    Filtros de la lista: `?status=A,B`, `?from=AAAA-MM-DD`, `?to=AAAA-MM-DD`,
    `?customer=<id>`, `?product=<id>` y `?source=whatsapp`.
    Orden: fecha de entrega (sin fecha al final) y creación.
    """

    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_serializer_class(self):
        return OrderSerializer if self.action == "list" else OrderDetailSerializer

    def get_queryset(self):
        # Meta.ordering no se aplica en consultas con agregación: se ordena aquí.
        queryset = Order.objects.with_totals().select_related("customer").order_by(*ORDERING)
        if self.action != "list":
            return queryset.prefetch_related("lines__product", "events")
        params = self.request.query_params
        if statuses := parse_statuses(params.get("status", "")):
            queryset = queryset.filter(status__in=statuses)
        if start := parse_date(params, "from"):
            queryset = queryset.filter(delivery_date__gte=start)
        if end := parse_date(params, "to"):
            queryset = queryset.filter(delivery_date__lte=end)
        if customer := params.get("customer", "").strip():
            if not customer.isdigit():
                raise ValidationError({"customer": ["Cliente inválido."]})
            queryset = queryset.filter(customer_id=int(customer))
        if product := params.get("product", "").strip():
            if not product.isdigit():
                raise ValidationError({"product": ["Producto inválido."]})
            # Exists y no un JOIN sobre las líneas: un JOIN alteraría las sumas de with_totals().
            queryset = queryset.filter(
                Exists(OrderLine.objects.filter(order=OuterRef("pk"), product_id=int(product)))
            )
        source = params.get("source", "").strip()
        if source == "whatsapp":
            queryset = queryset.filter(source=OrderSource.WHATSAPP)
        elif source:
            raise ValidationError({"source": ["Origen desconocido: usa «whatsapp»."]})
        return queryset

    def handle_exception(self, exc):
        if isinstance(exc, services.OrderValidationError):
            exc = ValidationError(exc.errors)
        elif isinstance(exc, services.OrderConflict):
            return Response(
                {"detail": exc.message, "code": exc.code, **exc.extra}, status=status.HTTP_409_CONFLICT
            )
        return super().handle_exception(exc)

    def detail_response(self, order_id: int, response_status=status.HTTP_200_OK) -> Response:
        order = (
            Order.objects.with_totals()
            .select_related("customer")
            .prefetch_related("lines__product", "events")
            .get(pk=order_id)
        )
        return Response(OrderDetailSerializer(order).data, status=response_status)

    def create(self, request):
        data = dict(validate(OrderWriteSerializer(data=request.data)))
        data.pop("update_customer_address", None)
        data.pop("allow_shortage", None)  # un pedido nuevo queda Pendiente: no reserva stock
        order = services.create_order(**data)
        return self.detail_response(order.pk, status.HTTP_201_CREATED)

    def partial_update(self, request, pk=None):
        order = self.get_object()
        data = dict(validate(OrderWriteSerializer(order, data=request.data, partial=True)))
        options = {key: data.pop(key) for key in LOCATION_OPTIONS if key in data}
        options["allow_shortage"] = data.pop("allow_shortage", False)
        changes = {key: value for key, value in data.items() if key != "customer"}
        services.update_order(order.pk, changes, **options)
        return self.detail_response(order.pk)

    @action(detail=False, methods=["get"], url_path="whatsapp-pending")
    def whatsapp_pending(self, request):
        """Pedidos hechos por WhatsApp sin confirmar: el contador del menú."""
        count = Order.objects.filter(source=OrderSource.WHATSAPP, status=OrderStatus.PENDING).count()
        return Response({"count": count})

    @action(detail=True, methods=["post"])
    def transition(self, request, pk=None):
        order = self.get_object()
        serializer = TransitionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.transition(
            order.pk, serializer.validated_data["to"], allow_shortage=serializer.validated_data["allow_shortage"]
        )
        return self.detail_response(order.pk)

    @action(detail=True, methods=["post"])
    def payment(self, request, pk=None):
        order = self.get_object()
        serializer = PaymentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.set_paid(order.pk, serializer.validated_data["is_paid"])
        return self.detail_response(order.pk)


class DeliveryFeeView(APIView):
    """`/api/settings/delivery-fee/`: cargo por despacho que toman los pedidos nuevos."""

    def get(self, request):
        return Response(DeliveryFeeSerializer(DeliverySettings.load()).data)

    def put(self, request):
        serializer = DeliveryFeeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        settings = DeliverySettings.load()
        settings.delivery_fee = serializer.validated_data["delivery_fee"]
        settings.save()
        return Response(DeliveryFeeSerializer(settings).data)
