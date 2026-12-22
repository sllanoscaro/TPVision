"""Endpoints internos de WhatsApp, protegidos como el resto de la API."""

from django.shortcuts import get_object_or_404
from rest_framework.response import Response
from rest_framework.views import APIView

from orders.models import Order

from .models import MessageKind, WhatsAppSettings
from .serializers import ContactSerializer, NotificationSerializer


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
    """`/api/orders/<id>/notifications/`: avisos del pedido, del más reciente al más antiguo."""

    def get(self, request, pk: int):
        order = get_object_or_404(Order, pk=pk)
        messages = order.whatsapp_messages.filter(kind=MessageKind.ORDER_STATUS).order_by("-created_at", "-id")
        return Response(NotificationSerializer(messages, many=True).data)
