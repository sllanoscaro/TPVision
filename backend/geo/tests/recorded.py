"""Respuestas de Google con la forma documentada, para probar sin red."""


def component(name: str, *types: str) -> dict:
    return {"long_name": name, "short_name": name, "types": [*types, "political"]}


def geocode_ok(formatted: str, lat: float, lng: float, commune: str) -> dict:
    return {
        "status": "OK",
        "results": [
            {
                "address_components": [
                    {"long_name": "0671", "short_name": "0671", "types": ["street_number"]},
                    {"long_name": "Avenida Alemania", "short_name": "Av. Alemania", "types": ["route"]},
                    component(commune, "locality"),
                    component(commune, "administrative_area_level_3"),
                    component("Cautín", "administrative_area_level_2"),
                    component("Araucanía", "administrative_area_level_1"),
                    {"long_name": "Chile", "short_name": "CL", "types": ["country", "political"]},
                ],
                "formatted_address": formatted,
                "geometry": {
                    "location": {"lat": lat, "lng": lng},
                    "location_type": "ROOFTOP",
                },
                "place_id": "ChIJ-prueba",
                "types": ["street_address"],
            }
        ],
    }


TEMUCO_OK = geocode_ok(
    "Av. Alemania 0671, 4791041 Temuco, Araucanía, Chile", -38.7359121, -72.6101234, "Temuco"
)

# Google ubicó en Temuco una dirección pedida para Padre Las Casas.
OTHER_COMMUNE = TEMUCO_OK

# Comuna escrita sin tilde y solo como administrative_area_level_3.
PLC_OK = {
    "status": "OK",
    "results": [
        {
            "address_components": [
                component("Padre las Casas", "administrative_area_level_3"),
                component("Cautín", "administrative_area_level_2"),
            ],
            "formatted_address": "Los Robles 123, Padre las Casas, Araucanía, Chile",
            "geometry": {"location": {"lat": -38.7669, "lng": -72.5973}},
            "types": ["street_address"],
        }
    ],
}

ZERO_RESULTS = {"status": "ZERO_RESULTS", "results": []}

REQUEST_DENIED = {
    "status": "REQUEST_DENIED",
    "results": [],
    "error_message": "The provided API key is invalid.",
}


def matrix(elements: list[tuple[int, int, int]]) -> list[dict]:
    """Elementos de Compute Route Matrix: (originIndex, destinationIndex, metros).

    Como en el JSON real, se omiten los valores por defecto (índice 0 y
    `status.code` 0).
    """
    result = []
    for origin, destination, meters in elements:
        element = {"status": {}, "condition": "ROUTE_EXISTS", "distanceMeters": meters}
        if origin:
            element["originIndex"] = origin
        if destination:
            element["destinationIndex"] = destination
        result.append(element)
    return result
