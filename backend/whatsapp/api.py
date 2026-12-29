"""Endpoints internos de WhatsApp, protegidos como el resto de la API."""

from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from inventory.serializers import shipment_data
from orders.models import Order

from . import audience, broadcasts
from .models import MessageKind, WhatsAppSettings
from .serializers import (
    BroadcastCreateSerializer,
    BroadcastPreviewSerializer,
    BroadcastTargetSerializer,
    ContactSerializer,
    NotificationSerializer,
)


class ContactView(APIView):
    """`/api/settings/whatsapp-contact/`: celular que entrega la respuesta automática."""

    def get(self, request):
        return Response(ContactSerializer(WhatsAppSettings.load()).data)

    def put(self, request):
        serializer = ContactSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        settings = WhatsAppSettings.load()
        settings.admin_phone = serializer.validated_data["admin_phone"]
        settings.save()
        return Response(ContactSerializer(settings).data)


class OrderNotificationsView(APIView):
    """`/api/orders/<id>/notifications/`: avisos y resúmenes del pedido, del más reciente al más antiguo."""

    def get(self, request, pk: int):
        order = get_object_or_404(Order, pk=pk)
        messages = order.whatsapp_messages.filter(
            kind__in=(MessageKind.ORDER_STATUS, MessageKind.ORDER_SUMMARY)
        ).order_by("-created_at", "-id")
        return Response(NotificationSerializer(messages, many=True).data)


class BroadcastView(APIView):
    """Traduce los conflictos de `whatsapp.broadcasts` a 409 `{detail, code}`."""

    def handle_exception(self, exc):
        if isinstance(exc, broadcasts.BroadcastConflict):
            return Response({"detail": exc.message, "code": exc.code}, status=status.HTTP_409_CONFLICT)
        return super().handle_exception(exc)


class BroadcastPreviewView(BroadcastView):
    """`GET /api/whatsapp/broadcasts/preview/?kind=SHIPMENT&shipment=1&commune=TEMUCO`:
    el texto, los destinatarios y cuántos clientes quedan fuera por cada motivo."""

    def get(self, request):
        serializer = BroadcastPreviewSerializer(data=request.query_params.dict())
        serializer.is_valid(raise_exception=True)
        kind, shipment, filters = (serializer.validated_data[name] for name in ("kind", "shipment", "filters"))
        broadcasts.ensure_not_voided(shipment)
        customers = audience.filtered(filters)
        recipients = list(audience.eligible(customers, kind, shipment))
        return Response(
            {
                "text": broadcasts.preview_text(kind, shipment, recipients[0].name if recipients else ""),
                "button": broadcasts.TEMPLATES[kind].button,
                "recipients": [{"id": c.pk, "name": c.name, "commune": c.commune} for c in recipients],
                "excluded": audience.excluded(customers, kind, shipment),
            }
        )


class BroadcastListView(BroadcastView):
    """`/api/whatsapp/broadcasts/`: `GET ?kind=…&shipment=…` da los envíos con su
    resultado, y `POST` envía a los clientes de `customers`."""

    def get(self, request):
        serializer = BroadcastTargetSerializer(data=request.query_params.dict())
        serializer.is_valid(raise_exception=True)
        kind, shipment = serializer.validated_data["kind"], serializer.validated_data["shipment"]
        return Response(
            {
                "shipment": shipment and shipment_data(shipment),
                "results": broadcasts.results(kind, shipment),
            }
        )

    def post(self, request):
        serializer = BroadcastCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        requested = set(data["customers"])
        broadcast = broadcasts.create(data["kind"], data["shipment"], data["filters"], list(requested))
        created = broadcast.messages.count()
        return Response(
            {"id": broadcast.pk, "created": created, "skipped": len(requested) - created},
            status=status.HTTP_201_CREATED,
        )
