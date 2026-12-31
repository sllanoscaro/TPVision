from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from rest_framework import status, viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from geo.models import LocationStatus

from .models import Customer, ShipmentNotices
from .normalization import InvalidMobileError, normalize_cl_mobile, normalize_search, only_digits
from .serializers import (
    CustomerSerializer,
    duplicate_phone_details,
    duplicate_phone_message,
)

HAS_ORDERS = "Este cliente tiene pedidos y no se puede eliminar. Puedes desactivarlo."


def truthy(value: str | None) -> bool:
    return (value or "").strip().lower() in {"1", "true", "si", "sí"}


def search_customers(queryset, text: str):
    """Busca por nombre (sin tildes ni mayúsculas) o por celular.

    Un texto sin letras se toma como celular: si es completo se normaliza y se
    compara exacto ("9 1234 5678" encuentra +56912345678); si no, se buscan
    sus dígitos dentro del número.
    """
    text = text.strip()
    if not text:
        return queryset
    if not any(ch.isalpha() for ch in text) and only_digits(text):
        try:
            return queryset.filter(phone=normalize_cl_mobile(text))
        except InvalidMobileError:
            return queryset.filter(phone__contains=only_digits(text))
    return queryset.filter(name_search__contains=normalize_search(text))


class CustomerViewSet(viewsets.ModelViewSet):
    """`/api/customers/`. La lista oculta los desactivados salvo `?include_inactive=1`
    y muestra solo los clientes con ubicación pendiente con `?location=pending`, o
    los que aceptan avisos de cargamento con `?shipment_notices=granted`, o los
    registrados por WhatsApp sin revisar con `?review=pending`."""

    serializer_class = CustomerSerializer
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        queryset = Customer.objects.all()
        if self.action != "list":
            return queryset
        params = self.request.query_params
        if not truthy(params.get("include_inactive")):
            queryset = queryset.filter(is_active=True)
        location = params.get("location", "").strip()
        if location == "pending":
            queryset = queryset.filter(location_status=LocationStatus.PENDING)
        elif location:
            raise ValidationError({"location": ["Filtro de ubicación desconocido: usa «pending»."]})
        notices = params.get("shipment_notices", "").strip()
        if notices == "granted":
            queryset = queryset.filter(shipment_notices=ShipmentNotices.GRANTED)
        elif notices:
            raise ValidationError({"shipment_notices": ["Filtro desconocido: usa «granted»."]})
        review = params.get("review", "").strip()
        if review == "pending":
            queryset = queryset.filter(needs_review=True)
        elif review:
            raise ValidationError({"review": ["Filtro desconocido: usa «pending»."]})
        return search_customers(queryset, params.get("q", ""))

    def create(self, request, *args, **kwargs):
        return self._save(self.get_serializer(data=request.data), status.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):
        serializer = self.get_serializer(self.get_object(), data=request.data, partial=True)
        return self._save(serializer, status.HTTP_200_OK)

    def _save(self, serializer, success_status):
        if not serializer.is_valid():
            body = dict(serializer.errors)
            existing = serializer.context.get("duplicate_of")
            if existing is not None:
                body["duplicate_of"] = duplicate_phone_details(existing)
            return Response(body, status=status.HTTP_400_BAD_REQUEST)
        try:
            # La restricción UNIQUE cubre dos registros simultáneos con el mismo celular.
            with transaction.atomic():
                serializer.save()
        except IntegrityError:
            others = Customer.objects.filter(phone=serializer.validated_data.get("phone"))
            if serializer.instance is not None:
                others = others.exclude(pk=serializer.instance.pk)
            existing = others.first()
            if existing is None:
                raise
            return Response(
                {
                    "phone": [duplicate_phone_message(existing)],
                    "duplicate_of": duplicate_phone_details(existing),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(serializer.data, status=success_status)

    def destroy(self, request, *args, **kwargs):
        customer = self.get_object()
        try:
            customer.delete()
        except ProtectedError:
            return Response(
                {"detail": HAS_ORDERS, "code": "has_orders"}, status=status.HTTP_409_CONFLICT
            )
        return Response(status=status.HTTP_204_NO_CONTENT)

