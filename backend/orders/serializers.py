from rest_framework import serializers

from customers.models import Commune, Customer
from products.models import Product

from . import services
from .models import Order, OrderEvent, OrderLine, OrderStatus

# --- Lectura -----------------------------------------------------------------


class OrderCustomerSerializer(serializers.ModelSerializer):
    """Datos del cliente que se muestran en el pedido (incluye su horario habitual)."""

    class Meta:
        model = Customer
        fields = [
            "id",
            "name",
            "phone",
            "is_active",
            "weekday_from",
            "weekday_to",
            "weekend_from",
            "weekend_to",
        ]


class OrderLineSerializer(serializers.ModelSerializer):
    product_label = serializers.CharField(source="product.label", read_only=True)
    line_total = serializers.SerializerMethodField()

    class Meta:
        model = OrderLine
        fields = ["id", "product", "product_label", "quantity", "unit_price", "line_total"]

    def get_line_total(self, line: OrderLine) -> int:
        return line.quantity * line.unit_price


class OrderEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderEvent
        fields = ["id", "kind", "from_status", "to_status", "detail", "created_at"]


class OrderSerializer(serializers.ModelSerializer):
    """Pedido de la lista. `allowed_transitions` y `editable_fields` evitan que el
    frontend duplique las reglas de estado."""

    customer = OrderCustomerSerializer(read_only=True)
    subtotal = serializers.IntegerField(read_only=True)
    bags = serializers.IntegerField(read_only=True)
    total = serializers.IntegerField(read_only=True)
    allowed_transitions = serializers.SerializerMethodField()
    editable_fields = serializers.SerializerMethodField()
    acceptance = serializers.CharField(read_only=True)

    class Meta:
        model = Order
        fields = [
            "id",
            "customer",
            "address",
            "commune",
            "latitude",
            "longitude",
            "formatted_address",
            "location_status",
            "delivery_date",
            "window_from",
            "window_to",
            "delivery_fee",
            "adjustment",
            "is_paid",
            "status",
            "source",
            "acceptance",
            "accepted_at",
            "created_at",
            "delivered_at",
            "subtotal",
            "bags",
            "total",
            "allowed_transitions",
            "editable_fields",
        ]
        read_only_fields = fields

    def get_allowed_transitions(self, order: Order) -> list[str]:
        return services.allowed_transitions(order.status)

    def get_editable_fields(self, order: Order) -> list[str]:
        return services.editable_fields(order.status)


class OrderDetailSerializer(OrderSerializer):
    lines = OrderLineSerializer(many=True, read_only=True)
    events = OrderEventSerializer(many=True, read_only=True)

    class Meta(OrderSerializer.Meta):
        fields = [*OrderSerializer.Meta.fields, "lines", "events"]
        read_only_fields = fields


# --- Escritura ---------------------------------------------------------------

AMOUNT_INVALID = "Ingresa un número entero de pesos, sin decimales."


class LineInputSerializer(serializers.Serializer):
    """Línea enviada por el frontend: producto y cantidad. El precio lo pone el servidor."""

    product = serializers.PrimaryKeyRelatedField(
        queryset=Product.objects.all(),
        error_messages={
            "required": "Elige un producto.",
            "null": "Elige un producto.",
            "does_not_exist": "El producto elegido no existe.",
            "incorrect_type": "Elige un producto.",
        },
    )
    quantity = serializers.IntegerField(
        min_value=1,
        max_value=100_000,
        error_messages={
            "required": services.INVALID_QUANTITY,
            "null": services.INVALID_QUANTITY,
            "invalid": services.INVALID_QUANTITY,
            "min_value": services.INVALID_QUANTITY,
            "max_value": "La cantidad es demasiado grande.",
        },
    )


class OrderWriteSerializer(serializers.Serializer):
    customer = serializers.PrimaryKeyRelatedField(
        queryset=Customer.objects.all(),
        error_messages={
            "required": "Elige un cliente.",
            "null": "Elige un cliente.",
            "does_not_exist": "El cliente elegido no existe.",
            "incorrect_type": "Elige un cliente.",
        },
    )
    lines = LineInputSerializer(
        many=True,
        allow_empty=False,
        error_messages={
            "required": services.NO_LINES,
            "null": services.NO_LINES,
            "empty": services.NO_LINES,
            "not_a_list": services.NO_LINES,
        },
    )
    address = serializers.CharField(max_length=200, required=False)
    commune = serializers.ChoiceField(choices=Commune.choices, required=False)
    delivery_date = serializers.DateField(required=False, allow_null=True)
    window_from = serializers.TimeField(required=False, allow_null=True)
    window_to = serializers.TimeField(required=False, allow_null=True)
    delivery_fee = serializers.IntegerField(
        min_value=0,
        max_value=10_000_000,
        required=False,
        error_messages={
            "invalid": AMOUNT_INVALID,
            "min_value": "El cargo por despacho no puede ser negativo.",
        },
    )
    adjustment = serializers.IntegerField(
        required=False,
        min_value=-10_000_000,
        max_value=10_000_000,
        error_messages={"invalid": AMOUNT_INVALID},
    )

    # Dirección distinta de la del cliente: token de una previsualización
    # confirmada o ubicación pendiente (ver orders.services).
    location_token = serializers.CharField(required=False, allow_blank=True)
    location_pending = serializers.BooleanField(required=False, default=False)
    # Solo al editar: la dirección corregida pasa también al cliente.
    update_customer_address = serializers.BooleanField(required=False, default=False)
    # Al editar un pedido Confirmado o En reparto: guardar aunque falte stock.
    allow_shortage = serializers.BooleanField(required=False, default=False)

    def validate_customer(self, customer: Customer) -> Customer:
        if self.instance is not None and customer.pk != self.instance.customer_id:
            raise serializers.ValidationError("El cliente de un pedido no se puede cambiar.")
        return customer


class TransitionSerializer(serializers.Serializer):
    to = serializers.ChoiceField(
        choices=OrderStatus.choices,
        error_messages={"invalid_choice": "Estado desconocido: «{input}»."},
    )
    # Confirmar aunque falte stock, después de un 409 `insufficient_stock`.
    allow_shortage = serializers.BooleanField(required=False, default=False)


class PaymentSerializer(serializers.Serializer):
    is_paid = serializers.BooleanField()


class DeliveryFeeSerializer(serializers.Serializer):
    delivery_fee = serializers.IntegerField(
        min_value=0,
        max_value=10_000_000,
        error_messages={
            "invalid": AMOUNT_INVALID,
            "min_value": "El cargo por despacho no puede ser negativo.",
        },
    )
    updated_at = serializers.DateTimeField(read_only=True)
