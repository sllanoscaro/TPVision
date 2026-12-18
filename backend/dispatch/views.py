from datetime import date

from django.db import transaction
from django.db.models import ProtectedError
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from orders.services import OrderConflict

from . import services
from .models import DispatchSettings, Route, RouteStatus, Vehicle
from .presenters import route_detail, route_list
from .serializers import DispatchSettingsSerializer, VehicleSerializer

VEHICLE_USED = "Este vehículo se usó en rutas y no se puede eliminar. Puedes desactivarlo."


class VehicleViewSet(viewsets.ModelViewSet):
    """`/api/vehicles/`. Lista todos los vehículos; `?active=1` solo los activos."""

    serializer_class = VehicleSerializer
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        queryset = Vehicle.objects.all()
        if self.action == "list" and self.request.query_params.get("active") in {"1", "true"}:
            queryset = queryset.filter(is_active=True)
        return queryset

    def destroy(self, request, *args, **kwargs):
        vehicle = self.get_object()
        try:
            vehicle.delete()
        except ProtectedError:
            return Response({"detail": VEHICLE_USED, "code": "vehicle_used"}, status=status.HTTP_409_CONFLICT)
        return Response(status=status.HTTP_204_NO_CONTENT)


class DispatchSettingsView(APIView):
    """`/api/settings/dispatch/`: origen de los despachos y precio del diésel."""

    def get(self, request):
        return Response(DispatchSettingsSerializer(DispatchSettings.load()).data)

    def put(self, request):
        with transaction.atomic():
            settings = DispatchSettings.objects.select_for_update().get(pk=DispatchSettings.load().pk)
            previous_origin = settings.origin
            serializer = DispatchSettingsSerializer(settings, data=request.data)
            serializer.is_valid(raise_exception=True)
            serializer.save()
            if settings.origin != previous_origin:
                # Las rutas en Borrador recalculan sus kilómetros con el nuevo origen;
                # las que ya salieron conservan los suyos.
                Route.objects.filter(status=RouteStatus.DRAFT).update(distance_m=None)
        return Response(DispatchSettingsSerializer(settings).data)


class DateInputSerializer(serializers.Serializer):
    date = serializers.DateField(
        error_messages={
            "required": "Elige la fecha de la ruta.",
            "null": "Elige la fecha de la ruta.",
            "invalid": "Usa una fecha con el formato AAAA-MM-DD.",
        }
    )


class RoutePatchSerializer(serializers.Serializer):
    vehicle = serializers.IntegerField(required=False)
    stop_order = serializers.ListField(child=serializers.IntegerField(), required=False, allow_empty=True)

    def validate(self, attrs):
        if ("vehicle" in attrs) == ("stop_order" in attrs):
            raise serializers.ValidationError("Envía el vehículo o el orden de las paradas.")
        return attrs


class AddStopsSerializer(serializers.Serializer):
    order_ids = serializers.ListField(child=serializers.IntegerField(), allow_empty=False)


class OutcomeSerializer(serializers.Serializer):
    delivered = serializers.BooleanField()


class RouteViewSet(viewsets.ViewSet):
    """`/api/routes/` y `/api/routes/{AAAA-MM-DD}/`: una ruta por fecha."""

    lookup_field = "date"
    lookup_value_regex = r"\d{4}-\d{2}-\d{2}"

    def handle_exception(self, exc):
        if isinstance(exc, services.RouteConflict):
            return Response(
                {"detail": exc.message, "code": exc.code, **exc.extra}, status=status.HTTP_409_CONFLICT
            )
        if isinstance(exc, OrderConflict):
            # Una transición de pedido rechazada al iniciar o al marcar una parada.
            return Response({"detail": exc.message, "code": exc.code}, status=status.HTTP_409_CONFLICT)
        return super().handle_exception(exc)

    def _day(self, value: str) -> date:
        try:
            day = date.fromisoformat(value)
        except ValueError:
            raise serializers.ValidationError({"date": ["Usa una fecha con el formato AAAA-MM-DD."]}) from None
        get_object_or_404(Route, date=day)
        return day

    def _detail(self, day: date, response_status=status.HTTP_200_OK) -> Response:
        return Response(route_detail(Route.objects.get(date=day)), status=response_status)

    def list(self, request):
        return Response(route_list(Route.objects.all()))

    def create(self, request):
        serializer = DateInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        route = services.generate(serializer.validated_data["date"])
        services.refresh_distance(route)
        return self._detail(route.date, status.HTTP_201_CREATED)

    def retrieve(self, request, date=None):
        day = self._day(date)
        # Recalcula los km pendientes de un Borrador (puede consultar a Google).
        services.refresh_distance(Route.objects.get(date=day))
        return self._detail(day)

    def partial_update(self, request, date=None):
        day = self._day(date)
        serializer = RoutePatchSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if "vehicle" in serializer.validated_data:
            services.set_vehicle(day, serializer.validated_data["vehicle"])
        else:
            services.reorder(day, serializer.validated_data["stop_order"])
        return self._detail(day)

    @action(detail=True, methods=["post"], url_path="stops")
    def add_stops(self, request, date=None):
        day = self._day(date)
        serializer = AddStopsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.add_stops(day, serializer.validated_data["order_ids"])
        services.refresh_distance(Route.objects.get(date=day))
        return self._detail(day)

    @action(detail=True, methods=["delete"], url_path=r"stops/(?P<order_id>\d+)")
    def remove_stop(self, request, date=None, order_id=None):
        day = self._day(date)
        services.remove_stop(day, int(order_id))
        return self._detail(day)

    @action(detail=True, methods=["post"], url_path=r"stops/(?P<order_id>\d+)/outcome")
    def outcome(self, request, date=None, order_id=None):
        day = self._day(date)
        serializer = OutcomeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.record_outcome(day, int(order_id), serializer.validated_data["delivered"])
        return self._detail(day)

    @action(detail=True, methods=["post"])
    def regenerate(self, request, date=None):
        day = self._day(date)
        route = services.regenerate(day)
        services.refresh_distance(route)
        return self._detail(day)

    @action(detail=True, methods=["post"])
    def start(self, request, date=None):
        day = self._day(date)
        services.start(day)
        return self._detail(day)
