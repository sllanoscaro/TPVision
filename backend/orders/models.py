from django.db import models
from django.db.models import F, Q, Sum, Value
from django.db.models.functions import Coalesce

from customers.models import Commune, Customer, window_is_valid
from geo.models import Located, location_is_consistent
from products.models import Product


class OrderStatus(models.TextChoices):
    PENDING = "PENDING", "Pendiente"
    CONFIRMED = "CONFIRMED", "Confirmado"
    OUT_FOR_DELIVERY = "OUT_FOR_DELIVERY", "En reparto"
    DELIVERED = "DELIVERED", "Entregado"
    FINALIZED = "FINALIZED", "Finalizado"
    CANCELLED = "CANCELLED", "Cancelado"
    RESCHEDULED = "RESCHEDULED", "Reprogramado"


class OrderSource(models.TextChoices):
    ADMIN = "ADMIN", "Registrado por el administrador"
    WHATSAPP = "WHATSAPP", "Hecho por el cliente en WhatsApp"


class Acceptance(models.TextChoices):
    """Si el cliente aceptó el pedido tal como está hoy. Se deriva, no se guarda."""

    NONE = "NONE", "Sin aceptar"
    CURRENT = "CURRENT", "Aceptado"
    OUTDATED = "OUTDATED", "Aceptó una versión anterior"


class OrderQuerySet(models.QuerySet):
    def with_totals(self):
        """Subtotal, bolsas y total calculados: nunca se guardan, así no se desincronizan."""
        return self.annotate(
            subtotal=Coalesce(Sum(F("lines__quantity") * F("lines__unit_price")), Value(0)),
            bags=Coalesce(Sum("lines__quantity"), Value(0)),
        ).annotate(total=F("subtotal") + F("delivery_fee") + F("adjustment"))


class Order(Located):
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="orders")
    # Copiadas del cliente al crear el pedido, junto con su ubicación; se pueden
    # cambiar solo para este pedido.
    address = models.CharField("dirección", max_length=200)
    commune = models.CharField("comuna", max_length=10, choices=Commune.choices)
    delivery_date = models.DateField(null=True, blank=True)
    window_from = models.TimeField(null=True, blank=True)
    window_to = models.TimeField(null=True, blank=True)
    delivery_fee = models.IntegerField("cargo por despacho")
    # Descuento (negativo) o recargo (positivo), en pesos.
    adjustment = models.IntegerField("ajuste", default=0)
    is_paid = models.BooleanField(default=False)
    # Quién hizo el pedido. No cambia al editarlo. `db_default` aquí y en
    # `version`: la versión anterior de la app puede seguir creando pedidos.
    source = models.CharField(
        "origen",
        max_length=10,
        choices=OrderSource.choices,
        default=OrderSource.ADMIN,
        db_default=OrderSource.ADMIN,
    )
    # Sube cuando cambia algo que el cliente ve en el resumen (orders.services).
    version = models.PositiveIntegerField(default=1, db_default=1)
    # Última versión que el cliente aceptó con el botón del resumen de WhatsApp.
    accepted_version = models.PositiveIntegerField(null=True, blank=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=OrderStatus.choices, default=OrderStatus.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    delivered_at = models.DateTimeField(null=True, blank=True)

    objects = OrderQuerySet.as_manager()

    class Meta:
        ordering = [F("delivery_date").asc(nulls_last=True), "-created_at", "-id"]
        constraints = [
            models.CheckConstraint(condition=Q(delivery_fee__gte=0), name="order_fee_not_negative"),
            models.CheckConstraint(condition=Q(commune__in=Commune.values), name="order_commune_valid"),
            models.CheckConstraint(condition=Q(status__in=OrderStatus.values), name="order_status_valid"),
            models.CheckConstraint(condition=window_is_valid("window"), name="order_window_valid"),
            models.CheckConstraint(condition=location_is_consistent(), name="order_location_consistent"),
            models.CheckConstraint(condition=Q(source__in=OrderSource.values), name="order_source_valid"),
            models.CheckConstraint(
                condition=Q(accepted_version__isnull=True, accepted_at__isnull=True)
                | Q(accepted_version__isnull=False, accepted_at__isnull=False, accepted_version__lte=F("version")),
                name="order_acceptance_consistent",
            ),
        ]

    def __str__(self) -> str:
        return f"Pedido #{self.pk}"

    @property
    def acceptance(self) -> str:
        if self.accepted_version is None:
            return Acceptance.NONE
        return Acceptance.CURRENT if self.accepted_version == self.version else Acceptance.OUTDATED


class OrderLine(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="lines")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="order_lines")
    quantity = models.IntegerField("cantidad de bolsas")
    # Precio vigente al agregar la línea: un cambio de precio posterior no lo altera.
    unit_price = models.IntegerField("precio por bolsa")

    class Meta:
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(condition=Q(quantity__gt=0), name="order_line_quantity_positive"),
            models.CheckConstraint(condition=Q(unit_price__gt=0), name="order_line_price_positive"),
            models.UniqueConstraint(fields=["order", "product"], name="order_line_product_unique"),
        ]


class OrderEventKind(models.TextChoices):
    STATUS_CHANGE = "STATUS_CHANGE", "Cambio de estado"
    BAGS_ADDED = "BAGS_ADDED", "Bolsas agregadas"
    STOCK_SHORTAGE = "STOCK_SHORTAGE", "Stock insuficiente"
    CUSTOMER_ACCEPTED = "CUSTOMER_ACCEPTED", "Aceptado por el cliente"
    CUSTOMER_CORRECTED = "CUSTOMER_CORRECTED", "Corregido por el cliente"


class ImmutableEventError(Exception):
    pass


class OrderEvent(models.Model):
    """Historial del pedido. Solo se insertan eventos: no se modifican ni se eliminan."""

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="events")
    kind = models.CharField(max_length=20, choices=OrderEventKind.choices)
    from_status = models.CharField(max_length=20, choices=OrderStatus.choices, null=True, blank=True)
    to_status = models.CharField(max_length=20, choices=OrderStatus.choices, null=True, blank=True)
    # BAGS_ADDED: las bolsas agregadas por producto. STOCK_SHORTAGE: la operación
    # ("confirm" o "edit") y las bolsas faltantes por producto. CUSTOMER_ACCEPTED: la
    # versión. CUSTOMER_CORRECTED: la versión, y las líneas y la entrega de antes y después.
    detail = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ImmutableEventError("El historial del pedido no se puede modificar.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ImmutableEventError("El historial del pedido no se puede eliminar.")


class DeliverySettings(models.Model):
    """Fila única (pk=1) con el cargo por despacho que toman los pedidos nuevos."""

    delivery_fee = models.IntegerField("cargo por despacho", default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(delivery_fee__gte=0), name="settings_fee_not_negative"),
            models.CheckConstraint(condition=Q(pk=1), name="settings_single_row"),
        ]

    @classmethod
    def load(cls) -> "DeliverySettings":
        settings, _ = cls.objects.get_or_create(pk=1)
        return settings
