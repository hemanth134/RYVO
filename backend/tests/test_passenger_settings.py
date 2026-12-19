import os
import sys
import unittest
from pathlib import Path

os.environ["DATABASE_URL"] = "sqlite://"
os.environ.setdefault("JWT_SECRET_KEY", "settings-tests-secret-only-key-32-chars")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from flask_jwt_extended import create_access_token
from app import Passenger, app, db


class PassengerSettingsTests(unittest.TestCase):
    def setUp(self):
        with app.app_context():
            db.drop_all()
            db.create_all()
            passenger = Passenger(
                name="Settings Test Customer",
                email="settings-customer@example.test",
                phone="9000000031",
                password_hash="not-a-real-password-hash"
            )
            db.session.add(passenger)
            db.session.commit()
            self.passenger_token = create_access_token(
                identity=str(passenger.id),
                additional_claims={"role": "passenger"}
            )
        self.client = app.test_client()

    def tearDown(self):
        with app.app_context():
            db.session.remove()
            db.drop_all()

    def test_customer_preferences_are_persisted_and_returned(self):
        headers = {"Authorization": f"Bearer {self.passenger_token}"}
        response = self.client.put(
            "/api/passenger/settings",
            headers=headers,
            json={
                "appearance": "dark",
                "communication_method": "sms",
                "nearby_driver_alert": True
            }
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json()["preferences"],
            {
                "appearance": "dark",
                "communication_method": "sms",
                "nearby_driver_alert": True
            }
        )
        fetched = self.client.get("/api/passenger/settings", headers=headers)
        self.assertEqual(fetched.status_code, 200)
        self.assertEqual(fetched.get_json()["preferences"]["appearance"], "dark")

    def test_settings_reject_invalid_preference_values(self):
        response = self.client.put(
            "/api/passenger/settings",
            headers={"Authorization": f"Bearer {self.passenger_token}"},
            json={
                "appearance": "system",
                "communication_method": "call",
                "nearby_driver_alert": False
            }
        )
        self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
