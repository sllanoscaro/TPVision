from django.db import models
from django.db.models import Q


def coordinate_field(verbose_name: str, **options) -> models.DecimalField:
    """Latitud o longitud con seis decimales (unos 10 cm)."""
    return models.DecimalField(verbose_name, max_digits=9, decimal_places=6, **options)


class LocationStatus(models.TextChoices):
    LOCATED = "LOCATED", "Ubicada"
    PENDING = "PENDING", "Ubicación pendiente"


class LegDistance(models.Model):
    """Caché de la distancia de manejo de un punto a otro, según Route Matrix.

    Cada par se consulta a Google una sola vez. Las coordenadas se comparan
    exactas: son `Decimal(9,6)`, no números de punto flotante.
    """

    from_lat = coordinate_field("latitud de origen")
    from_lng = coordinate_field("longitud de origen")
    to_lat = coordinate_field("latitud de destino")
    to_lng = coordinate_field("longitud de destino")
    meters = models.PositiveIntegerField("metros")
    fetched_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["from_lat", "from_lng", "to_lat", "to_lng"], name="leg_distance_pair_unique"
            ),
            models.CheckConstraint(condition=Q(meters__gte=0), name="leg_distance_meters_not_negative"),
        ]


def location_is_consistent() -> Q:
    """Ubicada con coordenadas, o pendiente sin ellas."""
    located = Q(
        location_status=LocationStatus.LOCATED, latitude__isnull=False, longitude__isnull=False
    )
    pending = Q(location_status=LocationStatus.PENDING, latitude__isnull=True, longitude__isnull=True)
    return located | pending


class Located(models.Model):
    """Campos de ubicación de una dirección (cliente u pedido)."""

    latitude = coordinate_field("latitud", null=True, blank=True)
    longitude = coordinate_field("longitud", null=True, blank=True)
    # Dirección tal como la interpretó Google; la escrita por el administrador es `address`.
    formatted_address = models.CharField("dirección según Google", max_length=300, null=True, blank=True)
    location_status = models.CharField(
        "estado de la ubicación",
        max_length=10,
        choices=LocationStatus.choices,
        default=LocationStatus.PENDING,
    )

    class Meta:
        # Cada modelo declara su propia CheckConstraint con location_is_consistent().
        abstract = True

    @property
    def point(self):
        from .points import Point

        if self.location_status != LocationStatus.LOCATED:
            return None
        return Point.of(self.latitude, self.longitude)

    def location_values(self) -> dict:
        return {
            "latitude": self.latitude,
            "longitude": self.longitude,
            "formatted_address": self.formatted_address,
            "location_status": self.location_status,
        }
