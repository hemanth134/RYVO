import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["DATABASE_URL"] = "sqlite://"
os.environ.setdefault("JWT_SECRET_KEY", "pricing-tests-secret-only-key-32-chars")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from flask_jwt_extended import create_access_token
from app import Admin, Passenger, app, db
from fare_engine import DEFAULT_RATES, RATE_TIERS


class PricingApiTests(unittest.TestCase):
    def setUp(self):
        with app.app_context():
            db.drop_all()
            db.create_all()
            from app import ensure_default_pricing_rates
            ensure_default_pricing_rates()
            admin = Admin(
                name="Pricing Test Admin",
                email="pricing-admin@example.test",
                phone="9000000011",
                password_hash="not-a-real-password-hash",
                role="admin",
                is_active=True
            )
            passenger = Passenger(
                name="Pricing Test Customer",
                email="pricing-customer@example.test",
                phone="9000000012",
                password_hash="not-a-real-password-hash"
            )
            db.session.add_all([admin, passenger])
            db.session.commit()
            self.admin_token = create_access_token(
                identity=str(admin.id),
                additional_claims={"role": "admin"}
            )
            self.passenger_token = create_access_token(
                identity=str(passenger.id),
                additional_claims={"role": "passenger"}
            )
        self.client = app.test_client()

    def tearDown(self):
        with app.app_context():
            db.session.remove()
            db.drop_all()

    def test_public_pricing_returns_seeded_per_person_rates(self):
        response = self.client.get("/api/pricing")
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertEqual(len(payload["rates"]), 12)
        bike_one_km = next(
            row for row in payload["rates"]
            if row["vehicle_group"] == "bike" and row["tier_key"] == "1"
        )
        self.assertEqual(bike_one_km["rate_per_km_person"], "10.00")
        self.assertEqual(payload["commission_rate_percent"], "5.00")

    def test_admin_pricing_rejects_anonymous_and_customer_accounts(self):
        self.assertEqual(
            self.client.get("/api/admin/pricing").status_code,
            401
        )
        response = self.client.get(
            "/api/admin/pricing",
            headers={"Authorization": f"Bearer {self.passenger_token}"}
        )
        self.assertEqual(response.status_code, 403)

    def test_admin_can_update_all_rate_bands(self):
        rates = [{
            "vehicle_group": group,
            "tier_key": tier["key"],
            "rate_per_km_person": DEFAULT_RATES[group][tier["key"]]
        } for group in DEFAULT_RATES for tier in RATE_TIERS]
        rates[0]["rate_per_km_person"] = "12.50"
        response = self.client.put(
            "/api/admin/pricing",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            json={"rates": rates}
        )
        self.assertEqual(response.status_code, 200)
        changed = next(
            row for row in response.get_json()["rates"]
            if row["vehicle_group"] == "bike" and row["tier_key"] == "1"
        )
        self.assertEqual(changed["rate_per_km_person"], "12.50")
        self.assertIsNotNone(changed["updated_by_admin_id"])

    def test_customer_quote_uses_latest_admin_saved_rate_per_passenger(self):
        rates = [{
            "vehicle_group": group,
            "tier_key": tier["key"],
            "rate_per_km_person": DEFAULT_RATES[group][tier["key"]]
        } for group in DEFAULT_RATES for tier in RATE_TIERS]
        rates = [
            {
                **rate,
                "rate_per_km_person": "9.50"
            } if rate["vehicle_group"] == "bike" and rate["tier_key"] == "2-5"
            else rate
            for rate in rates
        ]
        save_response = self.client.put(
            "/api/admin/pricing",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            json={"rates": rates}
        )
        self.assertEqual(save_response.status_code, 200)

        with patch("app.get_route", return_value={
            "pickup_location": "Pickup",
            "drop_location": "Destination",
            "distance_meters": 3000
        }):
            quote_response = self.client.post(
                "/api/pricing/quote",
                headers={"Authorization": f"Bearer {self.passenger_token}"},
                json={
                    "origin_place_id": "placeOrigin123",
                    "destination_place_id": "placeDestination123",
                    "vehicle_type": "bike",
                    "passenger_count": 1
                }
            )

        self.assertEqual(quote_response.status_code, 200)
        quote = quote_response.get_json()["quote"]
        self.assertEqual(quote["rate_per_km_per_person"], "9.50")
        self.assertEqual(quote["fare"], "28.50")
        self.assertEqual(quote["tier_key"], "2-5")

    def test_admin_cannot_save_partial_or_invalid_rate_table(self):
        response = self.client.put(
            "/api/admin/pricing",
            headers={"Authorization": f"Bearer {self.admin_token}"},
            json={"rates": [{
                "vehicle_group": "bike",
                "tier_key": "1",
                "rate_per_km_person": "-1"
            }]}
        )
        self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
