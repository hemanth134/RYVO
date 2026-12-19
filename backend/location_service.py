import json
import math
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen


GOOGLE_AUTOCOMPLETE_URL = "https://places.googleapis.com/v1/places:autocomplete"
GOOGLE_PLACE_DETAILS_URL = "https://places.googleapis.com/v1/places/"
GOOGLE_ROUTES_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"
ALLOWED_STATES = {"Andhra Pradesh", "Telangana"}


class LocationServiceError(ValueError):
    def __init__(self, message, status_code=400):
        super().__init__(message)
        self.status_code = status_code


def _request_json(url, api_key, payload=None, field_mask=None):
    headers = {
        "X-Goog-Api-Key": api_key,
        "Accept": "application/json",
    }
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode("utf-8")
    if field_mask:
        headers["X-Goog-FieldMask"] = field_mask

    req = Request(url, data=data, headers=headers)
    try:
        with urlopen(req, timeout=8) as response:
            result = json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, OSError, ValueError):
        raise LocationServiceError(
            "Google Maps could not complete the location request.",
            status_code=502
        )
    if not isinstance(result, dict):
        raise LocationServiceError(
            "Google Maps returned an invalid response.",
            status_code=502
        )
    return result


def autocomplete_locations(query, api_key):
    query = str(query or "").strip()
    if len(query) < 3 or len(query) > 120:
        raise LocationServiceError(
            "Enter between 3 and 120 characters to search for a place."
        )
    if not api_key:
        raise LocationServiceError(
            "Location search is not configured. Set GOOGLE_MAPS_SERVER_API_KEY.",
            status_code=503
        )

    response = _request_json(
        GOOGLE_AUTOCOMPLETE_URL,
        api_key,
        payload={
            "input": query,
            "includedRegionCodes": ["in"],
            "languageCode": "en",
            "locationRestriction": {
                "rectangle": {
                    "low": {"latitude": 12.4, "longitude": 76.4},
                    "high": {"latitude": 20.2, "longitude": 85.2},
                }
            },
        },
        field_mask=(
            "suggestions.placePrediction.placeId,"
            "suggestions.placePrediction.text,"
            "suggestions.placePrediction.structuredFormat"
        ),
    )
    suggestions = []
    for row in response.get("suggestions", []):
        prediction = row.get("placePrediction")
        if not isinstance(prediction, dict):
            continue
        place_id = prediction.get("placeId")
        label = (prediction.get("text") or {}).get("text")
        if not isinstance(place_id, str) or not isinstance(label, str):
            continue
        formatted = prediction.get("structuredFormat") or {}
        suggestions.append({
            "place_id": place_id,
            "label": label,
            "primary_text": (formatted.get("mainText") or {}).get("text", label),
            "secondary_text": (
                (formatted.get("secondaryText") or {}).get("text", "")
            ),
        })
        if len(suggestions) == 6:
            break
    return suggestions


def _place_details(place_id, api_key):
    response = _request_json(
        GOOGLE_PLACE_DETAILS_URL + quote(place_id, safe=""),
        api_key,
        field_mask="id,formattedAddress,addressComponents",
    )
    state = next(
        (
            component.get("longText")
            for component in response.get("addressComponents", [])
            if "administrative_area_level_1" in component.get("types", [])
        ),
        None
    )
    if state not in ALLOWED_STATES:
        raise LocationServiceError(
            "Choose pickup and destination locations in Andhra Pradesh or Telangana."
        )
    formatted_address = response.get("formattedAddress")
    if not isinstance(formatted_address, str) or not formatted_address:
        raise LocationServiceError(
            "Google Maps could not identify the selected address.",
            status_code=502
        )
    return formatted_address


def resolve_place(place_id, api_key):
    if not api_key:
        raise LocationServiceError(
            "Location search is not configured. Set GOOGLE_MAPS_SERVER_API_KEY.",
            status_code=503
        )
    if not isinstance(place_id, str) or not 5 <= len(place_id) <= 255:
        raise LocationServiceError("Choose a place from the location suggestions.")
    return _place_details(place_id, api_key)


def get_route(origin_place_id, destination_place_id, api_key):
    for place_id in (origin_place_id, destination_place_id):
        if not isinstance(place_id, str) or not 5 <= len(place_id) <= 255:
            raise LocationServiceError("Select pickup and destination from the suggestions.")
    if origin_place_id == destination_place_id:
        raise LocationServiceError("Pickup and destination must be different places.")
    if not api_key:
        raise LocationServiceError(
            "Road routing is not configured. Set GOOGLE_MAPS_SERVER_API_KEY.",
            status_code=503
        )

    origin = _place_details(origin_place_id, api_key)
    destination = _place_details(destination_place_id, api_key)
    response = _request_json(
        GOOGLE_ROUTES_URL,
        api_key,
        payload={
            "origin": {"placeId": origin_place_id},
            "destination": {"placeId": destination_place_id},
            "travelMode": "DRIVE",
            "routingPreference": "TRAFFIC_UNAWARE",
            "computeAlternativeRoutes": False,
            "units": "METRIC",
        },
        field_mask="routes.distanceMeters,routes.duration",
    )
    routes = response.get("routes")
    if not isinstance(routes, list) or not routes:
        raise LocationServiceError(
            "Google Maps could not find a drivable route between these places."
        )
    distance_meters = routes[0].get("distanceMeters")
    if isinstance(distance_meters, bool) or not isinstance(distance_meters, int) or distance_meters <= 0:
        raise LocationServiceError(
            "Google Maps returned an invalid route distance.",
            status_code=502
        )
    return {
        "pickup_location": origin,
        "drop_location": destination,
        "distance_meters": distance_meters,
    }


def get_live_route(origin_latitude, origin_longitude, destination_place_id, api_key):
    try:
        latitude = float(origin_latitude)
        longitude = float(origin_longitude)
    except (TypeError, ValueError):
        raise LocationServiceError("The driver's current location is invalid.")

    if (
        not math.isfinite(latitude)
        or not math.isfinite(longitude)
        or not -90 <= latitude <= 90
        or not -180 <= longitude <= 180
    ):
        raise LocationServiceError("The driver's current location is invalid.")
    if not isinstance(destination_place_id, str) or not 5 <= len(destination_place_id) <= 255:
        raise LocationServiceError("The destination for this booking is unavailable.")
    if not api_key:
        raise LocationServiceError(
            "Live routing is not configured. Set GOOGLE_MAPS_SERVER_API_KEY.",
            status_code=503
        )

    response = _request_json(
        GOOGLE_ROUTES_URL,
        api_key,
        payload={
            "origin": {
                "location": {
                    "latLng": {
                        "latitude": latitude,
                        "longitude": longitude
                    }
                }
            },
            "destination": {"placeId": destination_place_id},
            "travelMode": "DRIVE",
            "routingPreference": "TRAFFIC_AWARE",
            "computeAlternativeRoutes": False,
            "units": "METRIC",
        },
        field_mask=(
            "routes.distanceMeters,routes.duration,"
            "routes.polyline.encodedPolyline,"
            "routes.legs.endLocation.location"
        ),
    )
    routes = response.get("routes")
    if not isinstance(routes, list) or not routes:
        raise LocationServiceError(
            "Google Maps could not find a drivable route to the destination."
        )

    route = routes[0]
    distance_meters = route.get("distanceMeters")
    duration = route.get("duration")
    duration_seconds = None
    if isinstance(duration, str) and duration.endswith("s"):
        try:
            duration_seconds = float(duration[:-1])
        except ValueError:
            duration_seconds = None
    polyline = (route.get("polyline") or {}).get("encodedPolyline")
    legs = route.get("legs") or []
    end_location = (
        ((legs[0].get("endLocation") or {}).get("location") or {})
        if legs and isinstance(legs[0], dict) else {}
    )
    target = {
        "latitude": end_location.get("latitude"),
        "longitude": end_location.get("longitude"),
    }

    if (
        isinstance(distance_meters, bool)
        or not isinstance(distance_meters, int)
        or distance_meters <= 0
        or duration_seconds is None
        or not math.isfinite(duration_seconds)
        or duration_seconds <= 0
        or not isinstance(polyline, str)
        or not polyline
    ):
        raise LocationServiceError(
            "Google Maps returned an invalid live route.",
            status_code=502
        )

    return {
        "distance_meters": distance_meters,
        "duration_seconds": round(duration_seconds),
        "encoded_polyline": polyline,
        "target": target,
    }
