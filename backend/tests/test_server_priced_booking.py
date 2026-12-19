import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

os.environ["DATABASE_URL"] = "sqlite://"
os.environ.setdefault("JWT_SECRET_KEY", "booking-tests-secret-only-key-32-chars")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from flask_jwt_extended import create_access_token
from app import (
    Booking,
    BookingFareSnapshot,
    Driver,
    DriverApplication,
    Passenger,
    app,
    db,
    socketio,
)


class ServerPricedBookingTests(unittest.TestCase):
    def setUp(self):
        with app.app_context():
            db.drop_all()
            db.create_all()
            from app import ensure_default_pricing_rates
            ensure_default_pricing_rates()
            passenger = Passenger(
                name="Booking Test Customer",
                email="booking-customer@example.test",
                phone="9000000021",
                password_hash="not-a-real-password-hash"
            )
            db.session.add(passenger)
            db.session.commit()
            self.passenger_id = passenger.id
            self.passenger_token = create_access_token(
                identity=str(passenger.id),
                additional_claims={"role": "passenger"}
            )
        self.client = app.test_client()

    def create_tracking_booking(self, status="pending", driver_id=None):
        with app.app_context():
            booking = Booking(
                passenger_name="Booking Test Customer",
                passenger_phone="9000000021",
                pickup_location="Pickup",
                drop_location="Destination",
                pickup_datetime=datetime.now(timezone.utc),
                vehicle_type="sedan",
                status=status,
                driver_id=driver_id,
                passenger_id=self.passenger_id,
                driver_latitude=17.3 if status != "pending" else None,
                driver_longitude=78.4 if status != "pending" else None,
                location_updated_at=(
                    datetime.now(timezone.utc).replace(tzinfo=None)
                    if status != "pending" else None
                ),
            )
            db.session.add(booking)
            db.session.flush()
            db.session.add(BookingFareSnapshot(
                booking_id=booking.id,
                origin_place_id="placeOrigin123",
                destination_place_id="placeDestination123",
                distance_meters=7000,
                billable_distance_km=7,
                passenger_count=1,
                tier_key="short",
                rate_per_km_person=30,
                platform_commission=10,
                driver_share=200,
            ))
            db.session.commit()
            return booking.id

    def tearDown(self):
        with app.app_context():
            db.session.remove()
            db.drop_all()

    def test_booking_ignores_client_fare_and_saves_server_fare_snapshot(self):
        route = {
            "pickup_location": "Hyderabad, Telangana, India",
            "drop_location": "Warangal, Telangana, India",
            "distance_meters": 7000
        }
        with patch("app.get_route", return_value=route):
            response = self.client.post(
                "/api/bookings",
                headers={"Authorization": f"Bearer {self.passenger_token}"},
                json={
                    "origin_place_id": "placeOrigin123",
                    "destination_place_id": "placeDestination123",
                    "vehicle_type": "sedan",
                    "passenger_count": 2,
                    "pickup_datetime": datetime.now(timezone.utc).isoformat(),
                    "estimated_fare": 0.01
                }
            )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json()["fare"]["fare"], "210.00")
        with app.app_context():
            booking = Booking.query.one()
            snapshot = BookingFareSnapshot.query.one()
            self.assertEqual(float(booking.estimated_fare), 210.0)
            self.assertEqual(snapshot.passenger_count, 2)
            self.assertEqual(snapshot.distance_meters, 7000)
            self.assertEqual(float(snapshot.platform_commission), 10.5)
            self.assertEqual(float(snapshot.driver_share), 199.5)

    def test_booking_requires_place_ids_instead_of_client_supplied_addresses(self):
        response = self.client.post(
            "/api/bookings",
            headers={"Authorization": f"Bearer {self.passenger_token}"},
            json={
                "pickup_location": "Hyderabad",
                "drop_location": "Warangal",
                "vehicle_type": "sedan",
                "passenger_count": 1,
                "pickup_datetime": datetime.now(timezone.utc).isoformat(),
                "estimated_fare": 1
            }
        )
        self.assertEqual(response.status_code, 400)
        with app.app_context():
            self.assertEqual(Booking.query.count(), 0)

    def test_passenger_tracking_socket_only_joins_owned_booking(self):
        booking_id = self.create_tracking_booking()
        owner_socket = socketio.test_client(
            app,
            auth={"token": self.passenger_token}
        )
        self.assertTrue(owner_socket.is_connected())
        owner_socket.emit("join_tracking", {"booking_id": booking_id})
        self.assertTrue(any(
            event["name"] == "booking_status"
            for event in owner_socket.get_received()
        ))
        owner_socket.disconnect()

        with app.app_context():
            other_passenger = Passenger(
                name="Other Customer",
                email="other-customer@example.test",
                phone="9000000022",
                password_hash="not-a-real-password-hash"
            )
            db.session.add(other_passenger)
            db.session.commit()
            other_token = create_access_token(
                identity=str(other_passenger.id),
                additional_claims={"role": "passenger"}
            )

        other_socket = socketio.test_client(app, auth={"token": other_token})
        other_socket.emit("join_tracking", {"booking_id": booking_id})
        self.assertTrue(any(
            event["name"] == "tracking_error"
            for event in other_socket.get_received()
        ))
        other_socket.disconnect()

    def test_live_route_switches_from_pickup_to_dropoff_after_trip_starts(self):
        booking_id = self.create_tracking_booking("accepted")
        route = {
            "distance_meters": 4200,
            "duration_seconds": 600,
            "encoded_polyline": "test-polyline",
            "target": {"latitude": 17.4, "longitude": 78.5}
        }
        with patch("app.get_live_route", return_value=route) as get_live_route:
            response = self.client.get(
                f"/api/passenger/bookings/{booking_id}/route",
                headers={"Authorization": f"Bearer {self.passenger_token}"}
            )
            self.assertEqual(response.status_code, 200)
            self.assertEqual(
                get_live_route.call_args.args[2],
                "placeOrigin123"
            )

            with app.app_context():
                booking = db.session.get(Booking, booking_id)
                booking.status = "ongoing"
                db.session.commit()

            response = self.client.get(
                f"/api/passenger/bookings/{booking_id}/route",
                headers={"Authorization": f"Bearer {self.passenger_token}"}
            )
            self.assertEqual(response.status_code, 200)
            self.assertEqual(
                get_live_route.call_args.args[2],
                "placeDestination123"
            )

        with app.app_context():
            booking = db.session.get(Booking, booking_id)
            booking.location_updated_at = (
                datetime.now(timezone.utc).replace(tzinfo=None)
                - timedelta(minutes=3)
            )
            db.session.commit()
        with patch("app.get_live_route") as get_live_route:
            response = self.client.get(
                f"/api/passenger/bookings/{booking_id}/route",
                headers={"Authorization": f"Bearer {self.passenger_token}"}
            )
        self.assertEqual(response.status_code, 409)
        get_live_route.assert_not_called()

    def test_driver_location_updates_are_saved_and_sent_to_the_booking_room(self):
        with app.app_context():
            driver = Driver(
                name="Tracking Driver",
                email="tracking-driver@example.test",
                phone="9000000023",
                password_hash="not-a-real-password-hash"
            )
            db.session.add(driver)
            db.session.flush()
            db.session.add(DriverApplication(
                driver_id=driver.id,
                full_name=driver.name,
                vehicle_category="Sedan",
                vehicle_registration_number="TS09AB1234",
                encrypted_license_number="encrypted-test",
                identity_proof_type="PAN",
                profile_photo_file="photo",
                license_front_file="front",
                license_back_file="back",
                identity_document_file="identity",
                consent_at=datetime.now(timezone.utc),
                status="APPROVED",
            ))
            db.session.commit()
            driver_id = driver.id
            driver_token = create_access_token(
                identity=str(driver.id),
                additional_claims={"role": "driver"}
            )

        booking_id = self.create_tracking_booking("accepted", driver_id)
        other_booking_id = self.create_tracking_booking("ongoing", driver_id)
        passenger_socket = socketio.test_client(
            app,
            auth={"token": self.passenger_token}
        )
        passenger_socket.emit("join_tracking", {"booking_id": booking_id})
        passenger_socket.emit("join_tracking", {"booking_id": other_booking_id})
        passenger_socket.get_received()

        response = self.client.post(
            f"/api/driver/bookings/{booking_id}/location",
            headers={"Authorization": f"Bearer {driver_token}"},
            json={"latitude": 17.45, "longitude": 78.55}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["shared_booking_count"], 2)
        location_events = [
            event for event in passenger_socket.get_received()
            if event["name"] == "driver_location"
            and event["args"][0]["latitude"] == 17.45
        ]
        self.assertEqual(
            {event["args"][0]["booking_id"] for event in location_events},
            {booking_id, other_booking_id}
        )
        with app.app_context():
            booking = db.session.get(Booking, booking_id)
            self.assertEqual(booking.driver_latitude, 17.45)
            self.assertIsNotNone(booking.location_updated_at)
            other_booking = db.session.get(Booking, other_booking_id)
            self.assertEqual(other_booking.driver_latitude, 17.45)

        with patch("app.get_live_route", return_value={
            "distance_meters": 3000,
            "duration_seconds": 500,
            "encoded_polyline": "route",
            "target": {"latitude": 17.4, "longitude": 78.5}
        }):
            route_response = self.client.get(
                f"/api/driver/bookings/{booking_id}/route",
                headers={"Authorization": f"Bearer {driver_token}"}
            )
        self.assertEqual(route_response.status_code, 200)
        self.assertEqual(route_response.get_json()["distance_meters"], 3000)
        passenger_socket.disconnect()


if __name__ == "__main__":
    unittest.main()
