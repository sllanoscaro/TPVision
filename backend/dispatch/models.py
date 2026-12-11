from django.db import models
from django.db.models import Deferrable, Q

from customers.models import Commune
from geo.models import coordinate_field
from geo.points import Point
from orders.models import Order


class Vehicle(models.Model):
    """Vehículo de reparto. Uno usado en una ruta no se elimina: se desactiva."""

    name = models.CharField("nombre", max_length=80)
    capacity_kg = models.IntegerField("capacidad de carga (kg)")
    km_per_liter = models.DecimalField("rendimiento (km/l)", max_digits=5, decimal_places=2)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["capacity_kg", "id"]
        constraints = [
            models.CheckConstraint(condition=Q(capacity_kg__gt=0), name="vehicle_capacity_positive"),
            models.CheckConstraint(condition=Q(km_per_liter__gt=0), name="vehicle_km_per_liter_positive"),
        ]

    def __str__(self) -> str:
        return self.name


class DispatchSettings(models.Model):
    """Fila única (pk=1): origen de los despachos y precio del litro de diésel."""

    origin_address = models.CharField("dirección de origen", max_length=200, blank=True)
    origin_commune = models.CharField("comuna de origen", max_length=10, choices=Commune.choices, blank=True)
    origin_lat = coordinate_field("latitud de origen", null=True, blank=True)
    origin_lng = coordinate_field("longitud de origen", null=True, blank=True)
    origin_formatted = models.CharField("origen según Google", max_length=300, blank=True)
    # Pesos enteros; null hasta que el administrador lo configure.
    diesel_price = models.IntegerField("precio del litro de diésel", null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(pk=1), name="dispatch_settings_single_row"),
            models.CheckConstraint(
                condition=Q(diesel_price__isnull=True) | Q(diesel_price__gt=0),
                name="dispatch_settings_diesel_positive",
            ),
            models.CheckConstraint(
                condition=Q(origin_lat__isnull=True, origin_lng__isnull=True)
                | Q(origin_lat__isnull=False, origin_lng__isnull=False),
                name="dispatch_settings_origin_complete",
            ),
        ]

    @classmethod
    def load(cls) -> "DispatchSettings":
        settings, _ = cls.objects.get_or_create(pk=1)
        return settings

    @property
    def origin(self) -> Point | None:
        if self.origin_lat is None:
            return None
        return Point.of(self.origin_lat, self.origin_lng)


class RouteStatus(models.TextChoices):
    DRAFT = "DRAFT", "Borrador"
    IN_PROGRESS = "IN_PROGRESS", "En curso"
    FINISHED = "FINISHED", "Terminada"


ACTIVE_ROUTE_STATUSES = (RouteStatus.DRAFT, RouteStatus.IN_PROGRESS)


class Route(models.Model):
    """Ruta de despacho de una fecha. Hay como máximo una por fecha.

    Los kilómetros (`distance_m`) son la suma de los tramos origen → paradas →
    origen; `null` mientras están pendientes. Al terminar, se congelan el
    rendimiento, el precio del diésel y el costo.
    """

    date = models.DateField("fecha", unique=True)
    status = models.CharField(max_length=12, choices=RouteStatus.choices, default=RouteStatus.DRAFT)
    vehicle = models.ForeignKey(
        Vehicle, on_delete=models.PROTECT, related_name="routes", null=True, blank=True
    )
    distance_m = models.PositiveIntegerField("metros", null=True, blank=True)
    frozen_km_per_liter = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    frozen_diesel_price = models.IntegerField(null=True, blank=True)
    frozen_cost = models.IntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-date"]
        constraints = [
            models.CheckConstraint(condition=Q(status__in=RouteStatus.values), name="route_status_valid"),
        ]

    def __str__(self) -> str:
        return f"Ruta del {self.date:%d-%m-%Y}"


class RouteStop(models.Model):
    """Parada de una ruta. Su estado no se guarda: se deriva del estado del pedido."""

    route = models.ForeignKey(Route, on_delete=models.CASCADE, related_name="stops")
    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name="route_stops")
    position = models.PositiveIntegerField("posición")

    class Meta:
        ordering = ["route", "position"]
        constraints = [
            # Diferible: reordenar intercambia posiciones dentro de una transacción.
            models.UniqueConstraint(
                fields=["route", "position"],
                name="route_stop_position_unique",
                deferrable=Deferrable.DEFERRED,
            ),
            models.UniqueConstraint(fields=["route", "order"], name="route_stop_order_unique"),
        ]
