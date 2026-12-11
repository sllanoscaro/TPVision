import urllib.error
from decimal import Decimal

import pytest

from geo import google
from geo.points import Point

from . import recorded

# --- Geocoding ---------------------------------------------------------------


def test_geocode_dirección_encontrada(google_http):
    google_http.queue(recorded.TEMUCO_OK)

    result = google.geocode("Av. Alemania 0671", "Temuco")

    assert result.formatted_address == "Av. Alemania 0671, 4791041 Temuco, Araucanía, Chile"
    assert result.latitude == Decimal("-38.735912")
    assert result.longitude == Decimal("-72.610123")


def test_geocode_envía_los_parámetros_documentados(google_http):
    google_http.queue(recorded.TEMUCO_OK)

    google.geocode("Av. Alemania 0671", "Temuco")

    url = google_http.requests[0]["req"]
    assert url.startswith("https://maps.googleapis.com/maps/api/geocode/json?")
    assert google_http.query() == {
        "address": "Av. Alemania 0671, Temuco, Chile",
        "components": "country:CL",
        "region": "cl",
        "language": "es",
        "key": "clave-de-prueba",
    }
    assert google_http.requests[0]["timeout"] == google.TIMEOUT_SECONDS


def test_geocode_compara_la_comuna_sin_tildes_ni_mayúsculas(google_http):
    google_http.queue(recorded.PLC_OK)

    result = google.geocode("Los Robles 123", "Padre Las Casas")

    assert result.point == Point(Decimal("-38.766900"), Decimal("-72.597300"))


def test_geocode_sin_resultados(google_http):
    google_http.queue(recorded.ZERO_RESULTS)

    with pytest.raises(google.GeocodeError) as error:
        google.geocode("Calle Inexistente 999", "Temuco")
    assert error.value.code == "NOT_FOUND"


def test_geocode_resultado_en_otra_comuna(google_http):
    google_http.queue(recorded.OTHER_COMMUNE)

    with pytest.raises(google.GeocodeError) as error:
        google.geocode("Av. Alemania 0671", "Padre Las Casas")
    assert error.value.code == "OTHER_COMMUNE"


def test_geocode_key_rechazada(google_http):
    google_http.queue(recorded.REQUEST_DENIED)

    with pytest.raises(google.MapsUnavailable):
        google.geocode("Av. Alemania 0671", "Temuco")


@pytest.mark.parametrize(
    "failure",
    [
        urllib.error.URLError("sin red"),
        TimeoutError("timed out"),
        urllib.error.HTTPError("u", 500, "Error", {}, None),
    ],
)
def test_geocode_google_no_responde(google_http, failure):
    google_http.queue(failure)

    with pytest.raises(google.MapsUnavailable):
        google.geocode("Av. Alemania 0671", "Temuco")


def test_geocode_sin_key_no_consulta(google_http, settings):
    settings.GOOGLE_MAPS_API_KEY = ""

    with pytest.raises(google.MapsUnavailable):
        google.geocode("Av. Alemania 0671", "Temuco")
    assert google_http.requests == []


# --- Route Matrix ------------------------------------------------------------

A = Point.of("-38.7", "-72.6")
B = Point.of("-38.71", "-72.61")


def test_route_matrix_envía_traffic_unaware_y_field_mask(google_http):
    google_http.queue(recorded.matrix([(0, 0, 0), (0, 1, 1500), (1, 0, 1600), (1, 1, 0)]))

    result = google.route_matrix([A, B], [A, B])

    assert result[(A, B)] == 1500
    assert result[(B, A)] == 1600
    req = google_http.requests[0]["req"]
    assert req.full_url == google.MATRIX_URL
    assert req.get_header("X-goog-fieldmask") == "originIndex,destinationIndex,status,condition,distanceMeters"
    assert req.get_header("X-goog-api-key") == "clave-de-prueba"
    payload = google_http.payload()
    assert payload["travelMode"] == "DRIVE"
    assert payload["routingPreference"] == "TRAFFIC_UNAWARE"
    assert payload["origins"][1] == {
        "waypoint": {"location": {"latLng": {"latitude": -38.71, "longitude": -72.61}}}
    }


def test_route_matrix_omite_elementos_sin_ruta(google_http):
    google_http.queue(
        [
            {"destinationIndex": 1, "status": {"code": 5, "message": "NOT_FOUND"}},
            {"originIndex": 1, "condition": "ROUTE_NOT_FOUND"},
        ]
    )

    assert google.route_matrix([A, B], [A, B]) == {}


def test_route_matrix_divide_en_bloques_de_625_elementos(google_http):
    points = [Point.of(Decimal("-38.7") - Decimal(i) / 1000, "-72.6") for i in range(30)]
    google_http.queue([], [])

    google.route_matrix(points, points)

    # 30 destinos → 20 orígenes por bloque (600 elementos): dos solicitudes.
    sizes = [len(google_http.payload(i)["origins"]) for i in range(len(google_http.requests))]
    assert sizes == [20, 10]
    assert all(len(google_http.payload(i)["destinations"]) == 30 for i in range(2))


def test_route_matrix_sin_key(google_http, settings):
    settings.GOOGLE_MAPS_API_KEY = ""

    with pytest.raises(google.MapsUnavailable):
        google.route_matrix([A], [B])
