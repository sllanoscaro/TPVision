"""Receptores: cada cambio de estado del pedido queda en un OrderEvent, y de ahí
sale su aviso (ver notifications.on_order_event)."""

from django.db.models.signals import post_save
from django.dispatch import receiver

from orders.models import OrderEvent

from . import notifications


@receiver(post_save, sender=OrderEvent, dispatch_uid="whatsapp.order_event")
def notify_status_change(sender, instance, created, **kwargs):
    if created:
        notifications.on_order_event(instance)
