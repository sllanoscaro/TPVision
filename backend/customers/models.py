from django.db import models
from django.db.models import F, Q

from geo.models import Located, location_is_consistent

from .normalization import normalize_search


class Commune(models.TextChoices):
    """Comunas con cobertura de despacho."""

    TEMUCO = "TEMUCO", "Temuco"
    PADRE_LAS_CASAS = "PLC", "Padre Las Casas"


def window_is_valid(prefix: str) -> Q:
    """Franja vacía, o con inicio anterior al término."""
    start, end = f"{prefix}_from", f"{prefix}_to"
    # Se exigen ambas horas: en SQL, "inicio < NULL" no es falso y el CHECK lo aceptaría.
    both_empty = Q(**{f"{start}__isnull": True, f"{end}__isnull": True})
    ordered = Q(**{f"{start}__isnull": False, f"{end}__isnull": False, f"{start}__lt": F(end)})
    return both_empty | ordered


class Customer(Located):
    name = models.CharField("nombre", max_length=120)
    # Nombre en minúsculas y sin tildes, para buscar "jose" y encontrar "José".
    name_search = models.CharField(max_length=120, editable=False, db_index=True)
    # Siempre con el formato +569XXXXXXXX (ver normalization.normalize_cl_mobile).
    phone = models.CharField("celular", max_length=12)
    address = models.CharField("dirección", max_length=200)
    commune = models.CharField("comuna", max_length=10, choices=Commune.choices)
    # Horario habitual opcional: días laborales (lunes a viernes) y fin de semana.
    weekday_from = models.TimeField(null=True, blank=True)
    weekday_to = models.TimeField(null=True, blank=True)
    weekend_from = models.TimeField(null=True, blank=True)
    weekend_to = models.TimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name_search", "id"]
        constraints = [
            models.UniqueConstraint(fields=["phone"], name="customer_phone_unique"),
            models.CheckConstraint(
                condition=Q(commune__in=Commune.values), name="customer_commune_valid"
            ),
            models.CheckConstraint(condition=window_is_valid("weekday"), name="customer_weekday_window"),
            models.CheckConstraint(condition=window_is_valid("weekend"), name="customer_weekend_window"),
            models.CheckConstraint(condition=location_is_consistent(), name="customer_location_consistent"),
        ]

    def __str__(self) -> str:
        return self.name

    def save(self, *args, **kwargs):
        self.name_search = normalize_search(self.name)
        update_fields = kwargs.get("update_fields")
        if update_fields is not None and "name" in update_fields:
            kwargs["update_fields"] = {*update_fields, "name_search"}
        super().save(*args, **kwargs)
