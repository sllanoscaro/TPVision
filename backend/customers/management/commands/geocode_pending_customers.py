"""Ubica a los clientes con ubicación pendiente (se ejecuta una vez al habilitar
la ubicación de direcciones, y se puede repetir).

Se hace con un comando y no dentro de una migración, para que `migrate` no
dependa de la red.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from customers.models import Commune, Customer
from geo import google
from geo.models import LocationStatus
from orders.models import Order, OrderStatus

# Pedidos que todavía pueden entrar en una ruta.
OPEN_STATUSES = (OrderStatus.PENDING, OrderStatus.CONFIRMED)


class Command(BaseCommand):
    help = (
        "Ubica con Google a los clientes con ubicación pendiente y copia la ubicación "
        "a sus pedidos Pendientes y Confirmados con la misma dirección. Los que Google "
        "no encuentra en su comuna quedan con ubicación pendiente."
    )

    def handle(self, *args, **options):
        pending = Customer.objects.filter(location_status=LocationStatus.PENDING).order_by("id")
        located = not_found = orders_updated = 0
        for customer in pending:
            try:
                result = google.geocode(customer.address, Commune(customer.commune).label)
            except google.GeocodeError as exc:
                not_found += 1
                reason = "no encontrada" if exc.code == "NOT_FOUND" else "en otra comuna"
                self.stdout.write(f"  Pendiente: {customer.name} ({customer.address}): {reason}.")
                continue
            except google.MapsUnavailable as exc:
                raise CommandError(
                    f"Google no respondió ({exc}). Se ubicaron {located} clientes; vuelve a "
                    "ejecutar el comando para continuar con los demás."
                ) from exc
            orders_updated += self._save(customer, result)
            located += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Clientes ubicados: {located}. Con ubicación pendiente: {not_found}. "
                f"Pedidos actualizados: {orders_updated}."
            )
        )

    @staticmethod
    def _save(customer: Customer, result: google.GeocodeResult) -> int:
        values = {
            "latitude": result.latitude,
            "longitude": result.longitude,
            "formatted_address": result.formatted_address,
            "location_status": LocationStatus.LOCATED,
        }
        with transaction.atomic():
            # Solo si nadie cambió la dirección mientras se consultaba a Google.
            updated = Customer.objects.filter(
                pk=customer.pk,
                address=customer.address,
                commune=customer.commune,
                location_status=LocationStatus.PENDING,
            ).update(**values)
            if not updated:
                return 0
            return Order.objects.filter(
                customer=customer,
                status__in=OPEN_STATUSES,
                address=customer.address,
                commune=customer.commune,
                location_status=LocationStatus.PENDING,
            ).update(**values)
