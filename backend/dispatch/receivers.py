"""Receptores de las señales de pedidos (ver orders.signals)."""

from django.dispatch import receiver

from orders.signals import order_changed

from . import services


@receiver(order_changed, dispatch_uid="dispatch.order_changed")
def sync_routes(sender, order, fields, **kwargs):
    services.on_order_changed(order, fields)
