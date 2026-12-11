from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from customers.models import Commune

from . import google
from .location import make_token, maps_url

NOT_FOUND = (
    "No pudimos ubicar esta dirección. Revisa que esté bien escrita, o guárdala con "
    "ubicación pendiente."
)
OTHER_COMMUNE = (
    "Google ubicó esta dirección fuera de {commune}. Revisa la dirección y la comuna, o "
    "guárdala con ubicación pendiente."
)
UNAVAILABLE = (
    "No se pudo consultar la ubicación en Google. Puedes guardar la dirección con ubicación "
    "pendiente y corregirla más tarde."
)


class PreviewInputSerializer(serializers.Serializer):
    address = serializers.CharField(
        max_length=200, error_messages={"blank": "Escribe la dirección.", "required": "Escribe la dirección."}
    )
    commune = serializers.ChoiceField(
        choices=Commune.choices,
        error_messages={"invalid_choice": "Elige Temuco o Padre Las Casas.", "required": "Elige la comuna."},
    )


class PreviewView(APIView):
    """`POST /api/geo/preview/`: ubica una dirección sin guardarla.

    - 200: dirección interpretada, coordenadas, enlace y `location_token`.
    - 422: `NOT_FOUND` u `OTHER_COMMUNE`.
    - 503: `UNAVAILABLE` (Google no respondió o falta la key).
    """

    def post(self, request):
        serializer = PreviewInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        address = serializer.validated_data["address"]
        commune = serializer.validated_data["commune"]
        commune_name = Commune(commune).label
        try:
            result = google.geocode(address, commune_name)
        except google.GeocodeError as exc:
            message = NOT_FOUND if exc.code == "NOT_FOUND" else OTHER_COMMUNE.format(commune=commune_name)
            return Response(
                {"code": exc.code, "detail": message}, status=status.HTTP_422_UNPROCESSABLE_ENTITY
            )
        except google.MapsUnavailable:
            return Response(
                {"code": "UNAVAILABLE", "detail": UNAVAILABLE},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response(
            {
                "formatted_address": result.formatted_address,
                "latitude": f"{result.latitude:f}",
                "longitude": f"{result.longitude:f}",
                "maps_url": maps_url(result.point),
                "location_token": make_token(address, commune, result),
            }
        )
