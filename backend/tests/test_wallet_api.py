import os
import sys
import unittest
from datetime import datetime
from pathlib import Path

os.environ["DATABASE_URL"] = "sqlite://"
os.environ.setdefault("JWT_SECRET_KEY", "wallet-tests-secret-only-key-32-chars")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from flask_jwt_extended import create_access_token
from app import (
    Admin,
    Booking,
    Driver,
    DriverApplication,
    DriverWalletTransaction,
    app,
    db,
)


class WalletApiTests(unittest.TestCase):
    def setUp(self):
        with app.app_context():
            db.drop_all()
            db.create_all()
            driver = Driver(
                name="Wallet Test Driver",
                phone="9000000001",
                email="wallet-driver@example.test",
                password_hash="not-a-real-password-hash"
            )
            admin = Admin(
                name="Wallet Test Admin",
                email="wallet-admin@example.test",
                phone="9000000002",
                password_hash="not-a-real-password-hash",
                role="admin",
                is_active=True
            )
            db.session.add_all([driver, admin])
            db.session.flush()
            application = DriverApplication(
                driver_id=driver.id,
                full_name=driver.name,
                vehicle_category="Car",
                vehicle_registration_number="TEST-001",
                encrypted_license_number="test-encrypted-value",
                identity_proof_type="PAN",
                profile_photo_file="test-profile.jpg",
                license_front_file="test-front.jpg",
                license_back_file="test-back.jpg",
                identity_document_file="test-identity.jpg",
                consent_at=datetime(2026, 1, 1),
                status="APPROVED"
            )
            booking = Booking(
                passenger_name="Test Customer",
                passenger_phone="9000000003",
                pickup_location="Pickup",
                drop_location="Drop",
                pickup_datetime=datetime(2026, 1, 2, 10, 0),
                vehicle_type="Car",
                estimated_fare=100,
                status="completed",
                driver_id=driver.id
            )
            db.session.add_all([application, booking])
            db.session.commit()
            self.driver_id = driver.id
            self.admin_id = admin.id
            self.booking_id = booking.id
            self.driver_token = create_access_token(
                identity=str(driver.id),
                additional_claims={"role": "driver"}
            )
            self.admin_token = create_access_token(
                identity=str(admin.id),
                additional_claims={"role": "admin"}
            )
        self.client = app.test_client()

    def driver_headers(self):
        return {"Authorization": f"Bearer {self.driver_token}"}

    def admin_headers(self):
        return {"Authorization": f"Bearer {self.admin_token}"}

    def test_wallet_earning_and_manual_payout_lifecycle(self):
        empty_wallet = self.client.get(
            "/api/driver/wallet",
            headers=self.driver_headers()
        )
        self.assertEqual(empty_wallet.status_code, 200)
        self.assertEqual(
            empty_wallet.get_json()["wallet"]["available_balance"],
            "0.00"
        )

        earning = self.client.post(
            "/api/admin/wallet/earnings",
            headers=self.admin_headers(),
            json={
                "booking_id": self.booking_id,
                "amount": "20.00",
                "description": "Externally verified driver settlement"
            }
        )
        self.assertEqual(earning.status_code, 201)

        admin_wallet = self.client.get(
            "/api/admin/wallet",
            headers=self.admin_headers()
        )
        self.assertEqual(admin_wallet.status_code, 200)
        self.assertEqual(
            admin_wallet.get_json()["summary"]["total_earnings_recorded"],
            "20.00"
        )
        self.assertEqual(
            admin_wallet.get_json()["eligible_bookings"],
            []
        )

        duplicate_earning = self.client.post(
            "/api/admin/wallet/earnings",
            headers=self.admin_headers(),
            json={
                "booking_id": self.booking_id,
                "amount": "20.00",
                "description": "Duplicate settlement attempt"
            }
        )
        self.assertEqual(duplicate_earning.status_code, 409)

        payout = self.client.post(
            "/api/driver/wallet/payout-requests",
            headers=self.driver_headers(),
            json={"amount": "15.00"}
        )
        self.assertEqual(payout.status_code, 201)
        payout_id = payout.get_json()["payout_request"]["id"]

        reserved_wallet = self.client.get(
            "/api/driver/wallet",
            headers=self.driver_headers()
        ).get_json()
        self.assertEqual(
            reserved_wallet["wallet"]["available_balance"],
            "5.00"
        )
        self.assertEqual(reserved_wallet["wallet"]["reserved"], "15.00")

        overspend = self.client.post(
            "/api/driver/wallet/payout-requests",
            headers=self.driver_headers(),
            json={"amount": "6.00"}
        )
        self.assertEqual(overspend.status_code, 400)

        missing_reference = self.client.put(
            f"/api/admin/wallet/payout-requests/{payout_id}",
            headers=self.admin_headers(),
            json={"status": "PAID"}
        )
        self.assertEqual(missing_reference.status_code, 400)

        paid = self.client.put(
            f"/api/admin/wallet/payout-requests/{payout_id}",
            headers=self.admin_headers(),
            json={
                "status": "PAID",
                "transfer_reference": "TEST-TRANSFER-001"
            }
        )
        self.assertEqual(paid.status_code, 200)

        final_wallet = self.client.get(
            "/api/driver/wallet",
            headers=self.driver_headers()
        ).get_json()
        self.assertEqual(final_wallet["wallet"]["total_earned"], "20.00")
        self.assertEqual(final_wallet["wallet"]["total_paid"], "15.00")
        self.assertEqual(final_wallet["wallet"]["available_balance"], "5.00")
        self.assertEqual(final_wallet["payout_requests"][0]["status"], "PAID")
        self.assertEqual(len(final_wallet["transactions"]), 2)

    def test_admin_wallet_is_private_and_requires_admin_role(self):
        driver_access = self.client.get(
            "/api/admin/wallet",
            headers=self.driver_headers()
        )
        self.assertEqual(driver_access.status_code, 403)
        driver_write_access = self.client.post(
            "/api/admin/wallet/earnings",
            headers=self.driver_headers(),
            json={
                "booking_id": self.booking_id,
                "amount": "10.00",
                "description": "Should not be accepted"
            }
        )
        self.assertEqual(driver_write_access.status_code, 403)

        anonymous_access = self.client.get("/api/admin/wallet")
        self.assertEqual(anonymous_access.status_code, 401)

    def test_earnings_require_completed_bookings_and_valid_amounts(self):
        with app.app_context():
            pending_booking = Booking(
                passenger_name="Test Customer",
                passenger_phone="9000000003",
                pickup_location="Pickup",
                drop_location="Drop",
                pickup_datetime=datetime(2026, 1, 3, 10, 0),
                vehicle_type="Car",
                status="pending",
                driver_id=self.driver_id
            )
            db.session.add(pending_booking)
            db.session.commit()
            pending_booking_id = pending_booking.id

        invalid_amount = self.client.post(
            "/api/admin/wallet/earnings",
            headers=self.admin_headers(),
            json={
                "booking_id": self.booking_id,
                "amount": "1.001",
                "description": "Invalid decimal precision"
            }
        )
        self.assertEqual(invalid_amount.status_code, 400)

        pending_ride = self.client.post(
            "/api/admin/wallet/earnings",
            headers=self.admin_headers(),
            json={
                "booking_id": pending_booking_id,
                "amount": "10.00",
                "description": "Not a completed ride"
            }
        )
        self.assertEqual(pending_ride.status_code, 409)


if __name__ == "__main__":
    unittest.main()
