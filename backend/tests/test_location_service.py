import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from location_service import (
    LocationServiceError,
    autocomplete_locations,
    get_live_route,
    get_route,
)


class LocationServiceTests(unittest.TestCase):
    def test_autocomplete_returns_only_valid_google_place_suggestions(self):
        response = {
            "suggestions": [
                {
                    "placePrediction": {
                        "placeId": "ChIJ12345",
                        "text": {"text": "Hyderabad, Telangana, India"},
                        "structuredFormat": {
                            "mainText": {"text": "Hyderabad"},
                            "secondaryText": {"text": "Telangana, India"}
                        }
                    }
                },
                {"queryPrediction": {"text": {"text": "ignored"}}}
            ]
        }
        with patch("location_service._request_json", return_value=response):
            suggestions = autocomplete_locations("Hyderabad", "server-key")
        self.assertEqual(len(suggestions), 1)
        self.assertEqual(suggestions[0]["place_id"], "ChIJ12345")
        self.assertEqual(suggestions[0]["primary_text"], "Hyderabad")

    def test_route_uses_formatted_addresses_and_google_distance(self):
        place = {
            "formattedAddress": "Hyderabad, Telangana, India",
            "addressComponents": [{
                "longText": "Telangana",
                "types": ["administrative_area_level_1"]
            }]
        }
        with patch(
            "location_service._request_json",
            side_effect=[place, place, {"routes": [{"distanceMeters": 7123}]}]
        ) as request:
            route = get_route("placeOrigin123", "placeDestination123", "key")

        self.assertEqual(route["distance_meters"], 7123)
        self.assertEqual(route["pickup_location"], "Hyderabad, Telangana, India")
        self.assertEqual(request.call_count, 3)

    def test_route_rejects_places_outside_ap_and_telangana(self):
        place = {
            "formattedAddress": "Bengaluru, Karnataka, India",
            "addressComponents": [{
                "longText": "Karnataka",
                "types": ["administrative_area_level_1"]
            }]
        }
        with patch("location_service._request_json", return_value=place) as request:
            with self.assertRaisesRegex(LocationServiceError, "Andhra Pradesh"):
                get_route("placeOrigin123", "placeDestination123", "key")
        self.assertEqual(request.call_count, 1)

    def test_location_services_report_missing_server_key(self):
        with self.assertRaisesRegex(LocationServiceError, "GOOGLE_MAPS_SERVER_API_KEY") as error:
            autocomplete_locations("Hyderabad", "")
        self.assertEqual(error.exception.status_code, 503)

    def test_live_route_uses_driver_coordinates_and_returns_eta_and_polyline(self):
        response = {
            "routes": [{
                "distanceMeters": 12123,
                "duration": "900s",
                "polyline": {"encodedPolyline": "encoded-route"},
                "legs": [{
                    "endLocation": {
                        "location": {"latitude": 17.4, "longitude": 78.5}
                    }
                }]
            }]
        }
        with patch("location_service._request_json", return_value=response) as request:
            route = get_live_route(17.3, 78.4, "placeDestination123", "key")

        payload = request.call_args.kwargs["payload"]
        self.assertEqual(payload["origin"]["location"]["latLng"]["latitude"], 17.3)
        self.assertEqual(payload["destination"]["placeId"], "placeDestination123")
        self.assertEqual(route["distance_meters"], 12123)
        self.assertEqual(route["duration_seconds"], 900)
        self.assertEqual(route["encoded_polyline"], "encoded-route")

    def test_live_route_rejects_invalid_coordinates_before_request(self):
        with patch("location_service._request_json") as request:
            with self.assertRaisesRegex(LocationServiceError, "current location is invalid"):
                get_live_route(float("nan"), 78.4, "placeDestination123", "key")
        request.assert_not_called()


if __name__ == "__main__":
    unittest.main()
