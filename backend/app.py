import os
import os
import click
import uuid
import re
import io
import math
import mimetypes
from functools import wraps
from werkzeug.utils import secure_filename
from flask import send_from_directory
import secrets
from flask_cors import CORS
import smtplib
from pathlib import Path
from typing import Any, Optional, cast
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from email.message import EmailMessage

from flask import Flask, request, jsonify, send_from_directory, send_file, session
from flask_cors import CORS
from flask_socketio import SocketIO, emit, join_room
from flask_sqlalchemy import SQLAlchemy
from flask_bcrypt import Bcrypt
from flask_jwt_extended import (
    JWTManager,
    create_access_token,
    jwt_required,
    get_jwt_identity,
    get_jwt,
    verify_jwt_in_request,
    decode_token
)
from flask_jwt_extended.exceptions import JWTExtendedException
from jwt.exceptions import InvalidTokenError
from werkzeug.utils import secure_filename
from dotenv import load_dotenv
from sqlalchemy import URL, text
from sqlalchemy.orm import Mapped
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from cryptography.fernet import Fernet, InvalidToken
from fare_engine import (
    DEFAULT_RATES,
    FareInputError,
    MAX_CUSTOMER_PASSENGERS,
    RATE_TIERS,
    VEHICLE_CATEGORY_KEYS,
    VEHICLE_GROUPS,
    billable_distance_km,
    calculate_fare,
    rate_tier_for,
    vehicle_group_for
)
from location_service import (
    LocationServiceError,
    autocomplete_locations,
    get_live_route,
    get_route,
    resolve_place
)

from dotenv import load_dotenv
import os

load_dotenv()
# =====================================================
# 1. PROJECT CONFIGURATION
# =====================================================

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

app = Flask(__name__)

database_url = os.getenv("DATABASE_URL")
if not database_url:
    if os.getenv("DB_NAME"):
        database_url = URL.create(
            drivername="mysql+pymysql",
            username=os.getenv("DB_USER"),
            password=os.getenv("DB_PASSWORD"),
            host=os.getenv("DB_HOST"),
            port=int(os.getenv("DB_PORT", "3306")),
            database=os.getenv("DB_NAME")
        )
    else:
        database_url = f"sqlite:///{(BASE_DIR / 'lhb_travel.db').as_posix()}"

app.config.update(
    SQLALCHEMY_DATABASE_URI=database_url,
    SQLALCHEMY_TRACK_MODIFICATIONS=False,
    SECRET_KEY=os.getenv("SECRET_KEY") or os.getenv("JWT_SECRET_KEY"),
    JWT_SECRET_KEY=os.getenv("JWT_SECRET_KEY"),
    JWT_ACCESS_TOKEN_EXPIRES=timedelta(hours=12),
    MAX_CONTENT_LENGTH=10 * 1024 * 1024,
    UPLOAD_FOLDER=str(BASE_DIR / os.getenv("UPLOAD_FOLDER", "uploads"))
)
app.config["DRIVER_DOCUMENT_FOLDER"] = str(
    BASE_DIR / os.getenv("DRIVER_DOCUMENT_FOLDER", "private_driver_documents")
)

if not app.config["JWT_SECRET_KEY"]:
    raise RuntimeError("JWT_SECRET_KEY is missing in .env")

Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)

# =====================================================
# 2. CORS CONFIGURATION
# =====================================================

allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "FRONTEND_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:5174,http://127.0.0.1:5174"
    ).split(",")
    if origin.strip()
]
allowed_origins.extend([
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:5174",
    "http://127.0.0.1:5174",
    "http://localhost:5175",
    "http://127.0.0.1:5175",
    "http://localhost:5176",
    "http://127.0.0.1:5176",
    "http://localhost:5177",
    "http://127.0.0.1:5177"
])
allowed_origins = list(dict.fromkeys(allowed_origins))

CORS(app, resources={r"/api/*": {"origins": allowed_origins}})
socketio = SocketIO(
    app,
    cors_allowed_origins=allowed_origins,
    async_mode="threading"
)


# =====================================================
# 3. INITIALIZE EXTENSIONS
# =====================================================

db = SQLAlchemy(app)
bcrypt = Bcrypt(app)
jwt = JWTManager(app)


def utc_now_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


# =====================================================
# 4. DATABASE MODELS
# =====================================================

class BaseModel(db.Model):
    __abstract__ = True

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)


# ---------------- DRIVER MODEL ----------------

class Driver(BaseModel):

    __tablename__ = "driver"

    profile_image = db.Column(db.String(255), nullable=True)


    id = db.Column(db.Integer, primary_key=True)

    name = db.Column(db.String(100), nullable=False)

    phone = db.Column(
        db.String(20),
        unique=True,
        nullable=False
    )

    email = db.Column(
        db.String(120),
        unique=True,
        nullable=False
    )

    password_hash = db.Column(
        db.String(255),
        nullable=False
    )

    created_at = db.Column(
        db.DateTime,
        server_default=db.func.now()
    )
    is_active = db.Column(
        db.Boolean,
        default=True,
        nullable=False
)
    is_deleted = db.Column(
    db.Boolean,
    default=False,
    nullable=False
)
    vehicle: Mapped[Optional["Vehicle"]] = cast(
        Mapped[Optional["Vehicle"]],
        db.relationship(
        "Vehicle",
        backref="driver",
        uselist=False,
        cascade="all, delete-orphan"
        )
    )

with app.app_context():
    db.create_all()

class Admin(BaseModel):

    __tablename__ = "admins"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    name = db.Column(
        db.String(100),
        nullable=False
    )

    email = db.Column(
        db.String(120),
        unique=True,
        nullable=False
    )

    phone = db.Column(
        db.String(20),
        unique=True,
        nullable=False
    )

    password_hash = db.Column(
        db.String(255),
        nullable=False
    )

    role = db.Column(
        db.String(20),
        nullable=False,
        default="admin"
    )

    is_active = db.Column(
        db.Boolean,
        default=True,
        nullable=False
    )

    created_at = db.Column(
        db.DateTime,
        server_default=db.func.now()
    )


class RevokedAdminSession(BaseModel):
    __tablename__ = "revoked_admin_sessions"

    jti = db.Column(db.String(36), primary_key=True)
    expires_at = db.Column(db.DateTime, nullable=False)
    created_at = db.Column(
        db.DateTime,
        nullable=False,
        server_default=db.func.current_timestamp()
    )


# ---------------- VEHICLE MODEL ----------------

class Vehicle(BaseModel):

    __tablename__ = "vehicle"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    driver_id = db.Column(
        db.Integer,
        db.ForeignKey("driver.id"),
        unique=True,
        nullable=False
    )

    vehicle_type = db.Column(db.String(60))

    number_plate = db.Column(db.String(25))

    license_image = db.Column(db.String(255))

    vehicle_image = db.Column(db.String(255))


# ---------------- PASSWORD RESET OTP MODEL ----------------

class PasswordResetOTP(BaseModel):

    __tablename__ = "password_reset_otp"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    driver_id = db.Column(
        db.Integer,
        db.ForeignKey("driver.id", ondelete="CASCADE"),
        unique=True,
        nullable=False
    )

    otp_hash = db.Column(
        db.String(255),
        nullable=False
    )

    expires_at = db.Column(
        db.DateTime,
        nullable=False
    )

    attempts = db.Column(
        db.Integer,
        nullable=False,
        default=0
    )

    created_at = db.Column(
        db.DateTime,
        nullable=False,
        default=utc_now_naive
    )

# ---------------- PASSENGER MODEL ----------------

class Passenger(BaseModel):

    __tablename__ = "passengers"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    name = db.Column(
        db.String(100),
        nullable=False
    )

    phone = db.Column(
        db.String(20),
        unique=True,
        nullable=False
    )

    email = db.Column(
        db.String(120),
        unique=True,
        nullable=False
    )

    password_hash = db.Column(
        db.String(255),
        nullable=False
    )

    # Passenger Account Status
    is_active = db.Column(
        db.Boolean,
        default=True,
        nullable=False
    )

    # Passenger Soft Delete Status
    is_deleted = db.Column(
        db.Boolean,
        default=False,
        nullable=False
    )

    created_at = db.Column(
        db.DateTime,
        server_default=db.func.now()
    )

    bookings = db.relationship(
        "Booking",
        backref="passenger",
        lazy=True
    )

# ---------------- PASSENGER PASSWORD RESET OTP ----------------

class PassengerPasswordResetOTP(BaseModel):

    __tablename__ = "passenger_password_reset_otp"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    passenger_id = db.Column(
        db.Integer,
        db.ForeignKey("passengers.id", ondelete="CASCADE"),
        unique=True,
        nullable=False
    )

    otp_hash = db.Column(
        db.String(255),
        nullable=False
    )

    expires_at = db.Column(
        db.DateTime,
        nullable=False
    )

    attempts = db.Column(
        db.Integer,
        nullable=False,
        default=0
    )

    created_at = db.Column(
        db.DateTime,
        nullable=False,
        default=utc_now_naive
    )

# ---------------- BOOKING MODEL ----------------

class Booking(BaseModel):

    __tablename__ = "bookings"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    passenger_name = db.Column(
        db.String(100),
        nullable=False
    )

    passenger_phone = db.Column(
        db.String(15),
        nullable=False
    )

    pickup_location = db.Column(
        db.String(255),
        nullable=False
    )

    drop_location = db.Column(
        db.String(255),
        nullable=False
    )

    pickup_datetime = db.Column(
        db.DateTime,
        nullable=False
    )

    vehicle_type = db.Column(
        db.String(50),
        nullable=False
    )

    estimated_fare = db.Column(
        db.Numeric(10, 2),
        nullable=True
    )

    status = db.Column(
        db.String(20),
        nullable=False,
        default="pending"
    )

    driver_id = db.Column(
        db.Integer,
        db.ForeignKey("driver.id"),
        nullable=True
    )
    passenger_id = db.Column(
    db.Integer,
    db.ForeignKey("passengers.id", ondelete="SET NULL"),
    nullable=True
)
    # Driver Live Location
    driver_latitude = db.Column(
        db.Float,
        nullable=True
    )

    driver_longitude = db.Column(
        db.Float,
        nullable=True
    )

    location_updated_at = db.Column(
        db.DateTime,
        nullable=True
    )
    created_at = db.Column(
        db.DateTime,
        server_default=db.func.current_timestamp()
    )

    driver = db.relationship(
        "Driver",
        backref=db.backref("bookings", lazy=True)
    )


class RidePricingRate(BaseModel):
    __tablename__ = "ride_pricing_rates"
    __table_args__ = (
        db.UniqueConstraint(
            "vehicle_group",
            "tier_key",
            name="uq_ride_pricing_group_tier"
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    vehicle_group = db.Column(db.String(12), nullable=False, index=True)
    tier_key = db.Column(db.String(12), nullable=False)
    min_distance_km = db.Column(db.Integer, nullable=False)
    max_distance_km = db.Column(db.Integer, nullable=True)
    rate_per_km_person = db.Column(db.Numeric(10, 2), nullable=False)
    updated_by_admin_id = db.Column(
        db.Integer,
        db.ForeignKey("admins.id"),
        nullable=True
    )
    updated_at = db.Column(
        db.DateTime,
        nullable=False,
        server_default=db.func.current_timestamp(),
        onupdate=db.func.current_timestamp()
    )
    updated_by_admin = db.relationship("Admin")


class BookingFareSnapshot(BaseModel):
    __tablename__ = "booking_fare_snapshots"

    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(
        db.Integer,
        db.ForeignKey("bookings.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True
    )
    origin_place_id = db.Column(db.String(255), nullable=False)
    destination_place_id = db.Column(db.String(255), nullable=False)
    distance_meters = db.Column(db.Integer, nullable=False)
    billable_distance_km = db.Column(db.Integer, nullable=False)
    passenger_count = db.Column(db.Integer, nullable=False)
    tier_key = db.Column(db.String(12), nullable=False)
    rate_per_km_person = db.Column(db.Numeric(10, 2), nullable=False)
    platform_commission = db.Column(db.Numeric(10, 2), nullable=False)
    driver_share = db.Column(db.Numeric(10, 2), nullable=False)
    created_at = db.Column(
        db.DateTime,
        nullable=False,
        server_default=db.func.current_timestamp()
    )
    booking = db.relationship(
        "Booking",
        backref=db.backref("fare_snapshot", uselist=False)
    )


class PassengerPreference(BaseModel):
    __tablename__ = "passenger_preferences"

    id = db.Column(db.Integer, primary_key=True)
    passenger_id = db.Column(
        db.Integer,
        db.ForeignKey("passengers.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True
    )
    appearance = db.Column(db.String(8), nullable=False, default="light")
    communication_method = db.Column(
        db.String(8),
        nullable=False,
        default="call"
    )
    nearby_driver_alert = db.Column(db.Boolean, nullable=False, default=False)
    updated_at = db.Column(
        db.DateTime,
        nullable=False,
        server_default=db.func.current_timestamp(),
        onupdate=db.func.current_timestamp()
    )


class PassengerSavedPlace(BaseModel):
    __tablename__ = "passenger_saved_places"

    id = db.Column(db.Integer, primary_key=True)
    passenger_id = db.Column(
        db.Integer,
        db.ForeignKey("passengers.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    place_type = db.Column(db.String(8), nullable=False)
    label = db.Column(db.String(60), nullable=False)
    place_id = db.Column(db.String(255), nullable=False)
    address = db.Column(db.String(255), nullable=False)
    created_at = db.Column(
        db.DateTime,
        nullable=False,
        server_default=db.func.current_timestamp()
    )


def ensure_default_pricing_rates():
    if RidePricingRate.query.first():
        return

    for vehicle_group, tier_rates in DEFAULT_RATES.items():
        for tier in RATE_TIERS:
            rate = RidePricingRate()
            rate.vehicle_group = vehicle_group
            rate.tier_key = tier["key"]
            rate.min_distance_km = tier["min_km"]
            rate.max_distance_km = tier["max_km"]
            rate.rate_per_km_person = Decimal(tier_rates[tier["key"]])
            db.session.add(rate)
    db.session.commit()


class CustomerComplaint(BaseModel):
    __tablename__ = "customer_complaints"

    id = db.Column(db.Integer, primary_key=True)
    passenger_id = db.Column(
        db.Integer,
        db.ForeignKey("passengers.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    booking_id = db.Column(
        db.Integer,
        db.ForeignKey("bookings.id", ondelete="SET NULL"),
        nullable=True
    )
    subject = db.Column(db.String(120), nullable=False)
    message = db.Column(db.Text, nullable=False)
    status = db.Column(
        db.String(20),
        nullable=False,
        default="OPEN",
        index=True
    )
    resolution = db.Column(db.Text, nullable=True)
    reviewed_by_admin_id = db.Column(
        db.Integer,
        db.ForeignKey("admins.id"),
        nullable=True
    )
    created_at = db.Column(
        db.DateTime,
        nullable=False,
        server_default=db.func.current_timestamp()
    )
    updated_at = db.Column(
        db.DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        onupdate=lambda: datetime.now(timezone.utc).replace(tzinfo=None)
    )

    passenger = db.relationship("Passenger")
    booking = db.relationship("Booking")
    reviewed_by_admin = db.relationship("Admin")


# =====================================================
# BOOKING REJECTION MODEL
# =====================================================

class BookingRejection(BaseModel):

    __tablename__ = "booking_rejections"

    __table_args__ = (
        db.UniqueConstraint(
            "booking_id",
            "driver_id",
            name="uq_booking_driver_rejection"
        ),
    )

    id = db.Column(db.Integer, primary_key=True)

    booking_id = db.Column(
        db.Integer,
        db.ForeignKey("bookings.id", ondelete="CASCADE"),
        nullable=False
    )

    driver_id = db.Column(
        db.Integer,
        db.ForeignKey("driver.id", ondelete="CASCADE"),
        nullable=False
    )

    created_at = db.Column(
        db.DateTime,
        server_default=db.func.current_timestamp()
    )


class DriverApplication(BaseModel):
    __tablename__ = "driver_applications"

    id = db.Column(db.Integer, primary_key=True)
    driver_id = db.Column(
        db.Integer,
        db.ForeignKey("driver.id", ondelete="CASCADE"),
        unique=True,
        nullable=False
    )
    full_name = db.Column(db.String(100), nullable=False)
    vehicle_category = db.Column(db.String(30), nullable=False)
    vehicle_registration_number = db.Column(db.String(25), nullable=False)
    encrypted_license_number = db.Column(db.Text, nullable=False)
    identity_proof_type = db.Column(db.String(10), nullable=False)
    profile_photo_file = db.Column(db.String(255), nullable=False)
    license_front_file = db.Column(db.String(255), nullable=False)
    license_back_file = db.Column(db.String(255), nullable=False)
    identity_document_file = db.Column(db.String(255), nullable=False)
    consent_at = db.Column(db.DateTime, nullable=False)
    status = db.Column(
        db.String(32),
        nullable=False,
        default="NOT_SUBMITTED"
    )
    rejection_reason = db.Column(db.Text, nullable=True)
    submitted_at = db.Column(db.DateTime, nullable=True)
    reviewed_at = db.Column(db.DateTime, nullable=True)
    approved_by_admin_id = db.Column(
        db.Integer,
        db.ForeignKey("admins.id"),
        nullable=True
    )
    is_online = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(
        db.DateTime,
        nullable=False,
        server_default=db.func.current_timestamp()
    )
    updated_at = db.Column(
        db.DateTime,
        nullable=False,
        server_default=db.func.current_timestamp(),
        onupdate=db.func.current_timestamp()
    )


class DriverApplicationReview(BaseModel):
    __tablename__ = "driver_application_reviews"

    id = db.Column(db.Integer, primary_key=True)
    application_id = db.Column(
        db.Integer,
        db.ForeignKey("driver_applications.id", ondelete="CASCADE"),
        nullable=False
    )
    admin_id = db.Column(
        db.Integer,
        db.ForeignKey("admins.id"),
        nullable=False
    )
    action = db.Column(db.String(32), nullable=False)
    reason = db.Column(db.Text, nullable=True)
    created_at = db.Column(
        db.DateTime,
        nullable=False,
        server_default=db.func.current_timestamp()
    )


class DriverPayoutRequest(BaseModel):
    __tablename__ = "driver_payout_requests"

    id = db.Column(db.Integer, primary_key=True)
    driver_id = db.Column(
        db.Integer,
        db.ForeignKey("driver.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    status = db.Column(db.String(20), nullable=False, default="PENDING")
    transfer_reference = db.Column(db.String(120), nullable=True)
    rejection_reason = db.Column(db.String(500), nullable=True)
    reviewed_by_admin_id = db.Column(
        db.Integer,
        db.ForeignKey("admins.id"),
        nullable=True
    )
    created_at = db.Column(
        db.DateTime,
        nullable=False,
        server_default=db.func.current_timestamp()
    )
    reviewed_at = db.Column(db.DateTime, nullable=True)

    driver = db.relationship("Driver")
    reviewed_by_admin = db.relationship("Admin")


class DriverWalletTransaction(BaseModel):
    __tablename__ = "driver_wallet_transactions"
    __table_args__ = (
        db.UniqueConstraint(
            "booking_id",
            name="uq_driver_wallet_earning_booking"
        ),
        db.UniqueConstraint(
            "payout_request_id",
            name="uq_driver_wallet_payout_request"
        ),
        db.CheckConstraint("amount > 0", name="ck_driver_wallet_positive_amount"),
    )

    id = db.Column(db.Integer, primary_key=True)
    driver_id = db.Column(
        db.Integer,
        db.ForeignKey("driver.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    entry_type = db.Column(db.String(20), nullable=False)
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    booking_id = db.Column(
        db.Integer,
        db.ForeignKey("bookings.id", ondelete="SET NULL"),
        nullable=True
    )
    payout_request_id = db.Column(
        db.Integer,
        db.ForeignKey("driver_payout_requests.id", ondelete="SET NULL"),
        nullable=True
    )
    description = db.Column(db.String(240), nullable=False)
    created_by_admin_id = db.Column(
        db.Integer,
        db.ForeignKey("admins.id"),
        nullable=False
    )
    created_at = db.Column(
        db.DateTime,
        nullable=False,
        server_default=db.func.current_timestamp()
    )

    driver = db.relationship("Driver")
    booking = db.relationship("Booking")
    payout_request = db.relationship("DriverPayoutRequest")
    created_by_admin = db.relationship("Admin")


with app.app_context():
    db.create_all()
    ensure_default_pricing_rates()


@app.cli.command("create-admin")
def create_admin_command():
    """Provision an Admin account from a trusted backend console."""
    name = click.prompt("Admin name").strip()
    email = click.prompt("Admin email").strip().lower()
    phone = click.prompt("Admin phone").strip()
    password = click.prompt(
        "Admin password",
        hide_input=True,
        confirmation_prompt=True
    )

    if not name or not email or not phone:
        raise click.ClickException("Name, email, and phone are required.")
    if len(password) < 12:
        raise click.ClickException(
            "Admin passwords must be at least 12 characters."
        )
    existing = Admin.query.filter(
        (Admin.phone == phone) | (Admin.email == email)
    ).first()
    if existing:
        raise click.ClickException(
            "An Admin already exists with that phone number or email."
        )

    admin = Admin(
        name=name,
        email=email,
        phone=phone,
        password_hash=bcrypt.generate_password_hash(password).decode("utf-8"),
        role="admin",
        is_active=True
    )
    try:
        db.session.add(admin)
        db.session.commit()
    except IntegrityError as error:
        db.session.rollback()
        raise click.ClickException(
            "An Admin already exists with that phone number or email."
        ) from error

    click.echo(f"Admin account created for {email}.")


# =====================================================
# 5. HELPER FUNCTIONS
# =====================================================

def driver_json(driver):
    return {
        "id": driver.id,
        "name": driver.name,
        "phone": driver.phone,
        "email": driver.email,
        "is_active": driver.is_active,
        "is_deleted": driver.is_deleted,
        "created_at": (
            driver.created_at.isoformat()
            if driver.created_at else None
        )
    }


def upload_file(file, prefix):
    if not file or not file.filename:
        return None

    ext = Path(file.filename).suffix.lower()
    allowed_extensions = {".png", ".jpg", ".jpeg", ".webp", ".pdf"}

    if ext not in allowed_extensions:
        raise ValueError("Upload PNG, JPG, WEBP or PDF only.")

    safe_filename = secure_filename(file.filename)
    if not safe_filename:
        raise ValueError("Invalid filename.")

    filename = f"{prefix}_{safe_filename}"
    file_path = Path(app.config["UPLOAD_FOLDER"]) / filename
    file.save(file_path)
    return filename


def get_current_driver():
    if get_jwt().get("role") != "driver":
        return None

    identity = get_jwt_identity()
    try:
        driver_id = int(identity)
    except (TypeError, ValueError):
        return None
    return db.session.get(Driver, driver_id)


def current_admin():
    if get_jwt().get("role") != "admin":
        return None

    try:
        admin_id = int(get_jwt_identity())
    except (TypeError, ValueError):
        return None

    admin = db.session.get(Admin, admin_id)
    if not admin or not admin.is_active or admin.role != "admin":
        return None
    return admin


@jwt.token_in_blocklist_loader
def is_revoked_admin_session(_jwt_header, jwt_payload):
    del _jwt_header
    if jwt_payload.get("role") != "admin":
        return False
    jti = jwt_payload.get("jti")
    return bool(jti and db.session.get(RevokedAdminSession, jti))


def get_current_passenger():
    if get_jwt().get("role") != "passenger":
        return None

    try:
        passenger_id = int(get_jwt_identity())
    except (TypeError, ValueError):
        return None

    passenger = db.session.get(Passenger, passenger_id)
    if not passenger or not passenger.is_active or passenger.is_deleted:
        return None
    return passenger


def tracking_room(booking_id):
    return f"booking:{booking_id}"


@socketio.on("connect")
def authenticate_tracking_socket(auth):
    token = auth.get("token") if isinstance(auth, dict) else None
    if not isinstance(token, str) or not token:
        return False

    try:
        claims = decode_token(token)
        role = claims.get("role")
        subject = claims.get("sub")
        if not isinstance(subject, (str, int)):
            return False
        user_id = int(subject)
    except (JWTExtendedException, InvalidTokenError, TypeError, ValueError):
        return False

    if role != "passenger":
        return False
    passenger = db.session.get(Passenger, user_id)
    if not passenger or not passenger.is_active or passenger.is_deleted:
        return False

    session["tracking_role"] = role
    session["tracking_user_id"] = user_id
    session["tracking_token"] = token


@socketio.on("join_tracking")
def join_booking_tracking(data):
    if session.get("tracking_role") != "passenger":
        emit("tracking_error", {"message": "A customer session is required."})
        return

    try:
        claims = decode_token(session.get("tracking_token", ""))
        subject = claims.get("sub")
        if not isinstance(subject, (str, int)):
            emit("tracking_error", {"message": "Your session has expired. Sign in again."})
            return
        user_id = int(subject)
        raw_booking_id = data.get("booking_id") if isinstance(data, dict) else None
        booking_id = int(raw_booking_id) if isinstance(raw_booking_id, (str, int)) else 0
    except (JWTExtendedException, InvalidTokenError, TypeError, ValueError):
        emit("tracking_error", {"message": "Your session has expired. Sign in again."})
        return

    booking = Booking.query.filter_by(
        id=booking_id,
        passenger_id=user_id
    ).first()
    if not booking or booking.status not in {"pending", "accepted", "ongoing"}:
        emit("tracking_error", {"message": "This booking is not available for tracking."})
        return

    join_room(tracking_room(booking.id))
    emit("booking_status", {
        "booking_id": booking.id,
        "status": booking.status
    })
    if booking.driver_latitude is not None and booking.driver_longitude is not None:
        emit("driver_location", {
            "booking_id": booking.id,
            "latitude": booking.driver_latitude,
            "longitude": booking.driver_longitude,
            "updated_at": (
                booking.location_updated_at.isoformat() + "Z"
                if booking.location_updated_at else None
            )
        })


def complaint_json(complaint, include_customer=False):
    result = {
        "id": complaint.id,
        "passenger_id": complaint.passenger_id,
        "booking_id": complaint.booking_id,
        "subject": complaint.subject,
        "message": complaint.message,
        "status": complaint.status,
        "resolution": complaint.resolution,
        "reviewed_by_admin_id": complaint.reviewed_by_admin_id,
        "created_at": complaint.created_at.isoformat()
        if complaint.created_at else None,
        "updated_at": complaint.updated_at.isoformat()
        if complaint.updated_at else None
    }
    if include_customer:
        result["customer"] = {
            "name": complaint.passenger.name,
            "email": complaint.passenger.email,
            "phone": complaint.passenger.phone
        }
    return result


@app.before_request
def enforce_admin_role():
    if not request.path.startswith("/api/admin/"):
        return None
    if request.method == "OPTIONS" or request.endpoint == "admin_login":
        return None

    verify_jwt_in_request()
    if not current_admin():
        return jsonify({"message": "An active admin account is required."}), 403
    return None


@app.before_request
def enforce_customer_driver_role():
    if request.method == "OPTIONS":
        return None

    endpoint = request.endpoint
    public_endpoints = {
        "register",
        "login",
        "forgot_password",
        "reset_password",
        "passenger_register",
        "passenger_login",
        "passenger_forgot_password",
        "passenger_reset_password"
    }

    if request.path.startswith("/api/driver/application/documents/"):
        verify_jwt_in_request()
        role = get_jwt().get("role")
        if role == "admin":
            if not current_admin():
                return jsonify({"message": "An active admin account is required."}), 403
            return None
        required_role = "driver"
    elif request.path.startswith("/api/driver/"):
        if endpoint in public_endpoints:
            return None
        required_role = "driver"
    elif request.path.startswith("/api/passenger/"):
        if endpoint in public_endpoints:
            return None
        required_role = "passenger"
    elif request.path == "/api/bookings":
        required_role = "passenger"
    else:
        return None

    verify_jwt_in_request()
    if get_jwt().get("role") != required_role:
        return jsonify({
            "message": f"A {required_role} account is required."
        }), 403

    if required_role == "passenger" and not get_current_passenger():
        return jsonify({"message": "An active customer account is required."}), 403
    if required_role == "driver":
        driver = get_current_driver()
        if not driver or driver.is_deleted or not driver.is_active:
            return jsonify({"message": "An active driver account is required."}), 403
    return None


def document_cipher():
    key = os.getenv("LHB_DOCUMENT_ENCRYPTION_KEY")
    if not key:
        return None
    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, UnicodeEncodeError):
        return None


def application_json(application, admin_access=False):
    cipher = document_cipher()
    masked_license_number = None
    if application.encrypted_license_number and cipher:
        try:
            decrypted = cipher.decrypt(
                application.encrypted_license_number.encode("ascii")
            ).decode("utf-8")
            masked_license_number = "*" * max(len(decrypted) - 4, 0) + decrypted[-4:]
        except (InvalidToken, ValueError, UnicodeEncodeError):
            app.logger.exception("Unable to decrypt a driver licence number.")

    driver = db.session.get(Driver, application.driver_id)
    documents = {
        "profile_photo": "profile_photo",
        "license_front": "license_front",
        "license_back": "license_back",
        "identity_document": "identity_document"
    }

    payload = {
        "id": application.id,
        "driver_id": application.driver_id,
        "full_name": application.full_name,
        "phone": driver.phone if driver else None,
        "email": driver.email if driver else None,
        "vehicle_category": application.vehicle_category,
        "vehicle_registration_number": application.vehicle_registration_number,
        "license_number_masked": masked_license_number,
        "identity_proof_type": application.identity_proof_type,
        "identity_proof_status": "SUBMITTED",
        "status": application.status,
        "is_online": application.is_online,
        "rejection_reason": application.rejection_reason,
        "submitted_at": application.submitted_at.isoformat()
        if application.submitted_at else None,
        "reviewed_at": application.reviewed_at.isoformat()
        if application.reviewed_at else None,
        "documents": {
            key: (
                f"/api/driver/application/documents/{key}"
                + (f"?driver_id={application.driver_id}" if admin_access else "")
            )
            for key in documents
        }
    }
    return payload


def save_private_document(upload, image_only=False):
    if not upload or not upload.filename:
        raise ValueError("All required documents must be uploaded.")

    extension = Path(upload.filename).suffix.lower()
    allowed = {".png", ".jpg", ".jpeg", ".webp"}
    if not image_only:
        allowed.add(".pdf")
    if extension not in allowed:
        raise ValueError("Upload a PNG, JPG, WEBP image or PDF document.")

    signature = upload.stream.read(12)
    upload.stream.seek(0)
    is_valid_image = (
        signature.startswith(b"\x89PNG\r\n\x1a\n")
        or signature.startswith(b"\xff\xd8\xff")
        or (signature.startswith(b"RIFF") and signature[8:12] == b"WEBP")
    )
    is_valid_pdf = signature.startswith(b"%PDF-")
    content_matches_extension = (
        is_valid_pdf if extension == ".pdf" else is_valid_image
    )
    if not content_matches_extension:
        raise ValueError("The uploaded file content does not match a supported type.")

    folder = Path(app.config["DRIVER_DOCUMENT_FOLDER"])
    folder.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}{extension}"
    contents = upload.stream.read()
    cipher = document_cipher()
    if not cipher:
        raise ValueError("Document encryption is not configured.")
    (folder / filename).write_bytes(cipher.encrypt(contents))
    return filename


def approved_driver_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if get_jwt().get("role") != "driver":
            return jsonify({"message": "A driver account is required."}), 403

        driver = get_current_driver()
        if not driver or driver.is_deleted or not driver.is_active:
            return jsonify({"message": "Driver account is inactive."}), 403

        application = DriverApplication.query.filter_by(
            driver_id=driver.id
        ).first()
        if not application or application.status != "APPROVED":
            return jsonify({
                "message": "Driver verification approval is required.",
                "verification_status": (
                    application.status if application else "NOT_SUBMITTED"
                )
            }), 403
        return view(*args, **kwargs)
    return wrapped


def send_reset_otp_email(recipient, otp):
    """Send OTP through SMTP. Configure SMTP values in the .env file."""

    smtp_host = os.getenv("SMTP_HOST")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER")
    smtp_password = os.getenv("SMTP_PASSWORD")
    sender = os.getenv("SMTP_FROM") or smtp_user

    if not smtp_host or not smtp_user or not smtp_password or not sender:
        raise RuntimeError(
            "Email service is not configured. Check SMTP settings in .env."
        )

    message = EmailMessage()
    message["Subject"] = "LHB Travel Booking - Password Reset OTP"
    message["From"] = sender
    message["To"] = recipient
    message.set_content(
        f"""Hello,

Your LHB Travel Booking password reset OTP is: {otp}

This OTP is valid for 5 minutes and can be used only once.
Do not share this code with anyone.

If you did not request a password reset, you can ignore this email.

Regards,
LHB Travel Booking Team
"""
    )

    if smtp_port == 465:
        with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=20) as server:
            server.login(smtp_user, smtp_password)
            server.send_message(message)
    else:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=20) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(smtp_user, smtp_password)
            server.send_message(message)


# =====================================================
# 6. HOME / HEALTH / DATABASE CHECK APIs
# =====================================================

@app.get("/")
def home():
    return jsonify({
        "message": "LHB Backend is running successfully!",
        "status": "online",
        "application": "LHB Travel Booking",
        "version": "1.0.0"
    }), 200


@app.get("/api/health")
def health():
    return jsonify({"status": "ok", "service": "LHB API"}), 200


@app.get("/api/db-check")
def db_check():
    try:
        db.session.execute(text("SELECT 1"))
        return jsonify({
            "database": "connected",
            "status": "ok",
            "message": "MySQL connection successful!"
        }), 200
    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Database connection failed")
        return jsonify({
            "database": "disconnected",
            "status": "error",
            "message": "MySQL connection failed."
        }), 500


# =====================================================
# 7. DRIVER REGISTRATION API
# =====================================================

@app.post("/api/driver/register")
def register():
    data = request.get_json()

    name = str(data.get("name", "")).strip()
    phone = str(data.get("phone", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))

    if not all([name, phone, email, password]):
        return jsonify({"message": "All fields are required."}), 400

    if len(name) > 100 or not re.fullmatch(
        r"\+?[0-9][0-9 -]{5,19}", phone
    ):
        return jsonify({"message": "Enter a valid name and mobile number."}), 400
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return jsonify({"message": "Enter a valid email address."}), 400

    if len(password) < 8:
        return jsonify({
            "message": "Password must be at least 8 characters."
        }), 400

    existing = Driver.query.filter(
        (Driver.phone == phone) | (Driver.email == email)
    ).first()

    if existing:
        return jsonify({
            "message": "Phone or email is already registered."
        }), 409

    driver = Driver(
        name=name,
        phone=phone
    )
    driver.email = email
    driver.password_hash = bcrypt.generate_password_hash(password).decode("utf-8")

    try:
        db.session.add(driver)
        db.session.commit()

        access_token = create_access_token(
            identity=str(driver.id),
            additional_claims={"role": "driver"}
        )

        return jsonify({
            "message": "Account created successfully.",
            "access_token": access_token,
            "driver": driver_json(driver)
        }), 201

    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Driver registration failed")
        return jsonify({
            "message": "Database error. Registration failed."
        }), 500

# =====================================================
# PASSENGER REGISTRATION API
# =====================================================

@app.post("/api/passenger/register")
def passenger_register():

    data = request.get_json()

    if not data:
        return jsonify({
            "message": "Request body is required."
        }), 400

    name = data.get("name", "").strip()
    phone = data.get("phone", "").strip()
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")

    if not all([name, phone, email, password]):
        return jsonify({
            "message": "All fields are required."
        }), 400

    if len(password) < 8:
        return jsonify({
            "message": "Password must contain at least 8 characters."
        }), 400

    try:
        existing_passenger = Passenger.query.filter(
            db.or_(
                Passenger.email == email,
                Passenger.phone == phone
            )
        ).first()

        if existing_passenger:
            return jsonify({
                "message": "Email or phone number already registered."
            }), 409

        hashed_password = bcrypt.generate_password_hash(
            password
        ).decode("utf-8")

        passenger = Passenger()
        passenger.name = name
        passenger.phone = phone
        passenger.email = email
        passenger.password_hash = hashed_password

        db.session.add(passenger)
        db.session.commit()

        return jsonify({
            "message": "Passenger registered successfully.",
            "passenger": {
                "id": passenger.id,
                "name": passenger.name,
                "phone": passenger.phone,
                "email": passenger.email,
                "created_at": (
                    passenger.created_at.isoformat()
                    if passenger.created_at else None
                )
            }
        }), 201

    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Passenger registration failed")

        return jsonify({
            "message": "Database error during passenger registration."
        }), 500

# =====================================================
# PASSENGER LOGIN API
# =====================================================

@app.post("/api/passenger/login")
def passenger_login():

    data = request.get_json()

    if not data:
        return jsonify({
            "message": "Request body is required."
        }), 400

    identifier = data.get("email") or data.get("phone")
    password = data.get("password")

    if not identifier or not password:
        return jsonify({
            "message": "Email/Phone and password are required."
        }), 400

    try:
        passenger = Passenger.query.filter(
            db.or_(
                Passenger.email == identifier.strip().lower(),
                Passenger.phone == identifier.strip()
            )
        ).first()

        if not passenger or not bcrypt.check_password_hash(
            passenger.password_hash,
            password
        ):
            return jsonify({
                "message": "Invalid email/phone or password."
            }), 401

        access_token = create_access_token(
            identity=str(passenger.id),
            additional_claims={"role": "passenger"},
            expires_delta=timedelta(hours=12)
        )

        return jsonify({
            "message": "Passenger login successful.",
            "access_token": access_token,
            "passenger": {
                "id": passenger.id,
                "name": passenger.name,
                "email": passenger.email,
                "phone": passenger.phone
            }
        }), 200

    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Passenger login failed")

        return jsonify({
            "message": "Database error during passenger login."
        }), 500


@app.get("/api/passenger/complaints")
@jwt_required()
def list_passenger_complaints():
    passenger = get_current_passenger()
    if not passenger:
        return jsonify({"message": "An active customer account is required."}), 403

    try:
        complaints = CustomerComplaint.query.filter_by(
            passenger_id=passenger.id
        ).order_by(CustomerComplaint.created_at.desc()).limit(100).all()
        return jsonify({
            "complaints": [complaint_json(item) for item in complaints]
        }), 200
    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Customer complaint list loading failed")
        return jsonify({
            "message": "Database error while loading support requests."
        }), 500


@app.post("/api/passenger/complaints")
@jwt_required()
def create_passenger_complaint():
    passenger = get_current_passenger()
    if not passenger:
        return jsonify({"message": "An active customer account is required."}), 403

    data = request.get_json(silent=True) or {}
    subject = str(data.get("subject", "")).strip()
    message = str(data.get("message", "")).strip()
    raw_booking_id = data.get("booking_id")

    if len(subject) < 3 or len(subject) > 120:
        return jsonify({
            "message": "Subject must be between 3 and 120 characters."
        }), 400
    if len(message) < 10 or len(message) > 5000:
        return jsonify({
            "message": "Message must be between 10 and 5000 characters."
        }), 400

    booking_id = None
    if raw_booking_id not in (None, ""):
        try:
            booking_id = int(raw_booking_id)
        except (TypeError, ValueError):
            return jsonify({"message": "Enter a valid booking ID."}), 400
        if booking_id < 1:
            return jsonify({"message": "Enter a valid booking ID."}), 400
        try:
            booking = Booking.query.filter_by(
                id=booking_id,
                passenger_id=passenger.id
            ).first()
        except SQLAlchemyError:
            db.session.rollback()
            app.logger.exception("Customer booking lookup for complaint failed")
            return jsonify({
                "message": "Unable to validate the booking."
            }), 500
        if not booking:
            return jsonify({
                "message": "That booking does not belong to your account."
            }), 404

    complaint = CustomerComplaint(
        passenger_id=passenger.id,
        booking_id=booking_id,
        subject=subject,
        message=message
    )
    try:
        db.session.add(complaint)
        db.session.commit()
        db.session.refresh(complaint)
        return jsonify({
            "message": "Your complaint has been submitted.",
            "complaint": complaint_json(complaint)
        }), 201
    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Customer complaint submission failed")
        return jsonify({
            "message": "Database error while submitting your complaint."
        }), 500
    
# =====================================================
# 8. DRIVER LOGIN API
# =====================================================

@app.post("/api/driver/login")
def login():
    data = request.get_json(silent=True) or {}

    phone = str(data.get("phone", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))

    if not password or (not phone and not email):
        return jsonify({
            "message": "Phone number or email and password are required."
        }), 400

    if email:
        driver = Driver.query.filter_by(email=email).first()
    else:
        driver = Driver.query.filter_by(phone=phone).first()

    if not driver or not bcrypt.check_password_hash(
        driver.password_hash, password
    ):
        return jsonify({
            "message": "Invalid email/phone number or password."
        }), 401

    access_token = create_access_token(
        identity=str(driver.id),
        additional_claims={"role": "driver"}
    )

    return jsonify({
        "message": "Login successful.",
        "access_token": access_token,
        "driver": driver_json(driver)
    }), 200


@app.post("/api/admin/login")
def admin_login():

    data = request.get_json(silent=True) or {}

    phone = str(data.get("phone", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))

    if not password or (not phone and not email):
        return jsonify({
            "message": "Phone number or email and password are required."
        }), 400

    if email:
        admin = Admin.query.filter_by(email=email).first()
    else:
        admin = Admin.query.filter_by(phone=phone).first()

    if not admin or not bcrypt.check_password_hash(
        admin.password_hash, password
    ):
        return jsonify({
            "message": "Invalid email/phone number or password."
        }), 401

    if not admin.is_active:
        return jsonify({
            "message": "Your admin account is inactive."
        }), 403
    if admin.role != "admin":
        return jsonify({
            "message": "This account is not authorized for Admin access."
        }), 403

    access_token = create_access_token(
        identity=str(admin.id),
        additional_claims={"role": "admin"},
        expires_delta=timedelta(hours=8)
    )

    return jsonify({
        "message": "Admin login successful.",
        "access_token": access_token,
        "admin": {
            "id": admin.id,
            "name": admin.name,
            "email": admin.email,
            "phone": admin.phone,
            "role": admin.role
        }
    }), 200


@app.post("/api/admin/logout")
@jwt_required()
def admin_logout():
    token = get_jwt()
    try:
        db.session.query(RevokedAdminSession).filter(
            RevokedAdminSession.expires_at
            <= datetime.now(timezone.utc).replace(tzinfo=None)
        ).delete(synchronize_session=False)
        db.session.add(RevokedAdminSession(
            jti=token["jti"],
            expires_at=datetime.fromtimestamp(
                token["exp"], timezone.utc
            ).replace(tzinfo=None)
        ))
        db.session.commit()
        return jsonify({"message": "Admin session ended."}), 200
    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Admin logout session revocation failed")
        return jsonify({
            "message": "Unable to securely end the Admin session."
        }), 500


@app.put("/api/driver/change-password")
@jwt_required()
def change_driver_password():

    driver = get_current_driver()

    if not driver:
        return jsonify({
            "message": "Driver not found."
        }), 404

    if not driver.is_active or driver.is_deleted:
        return jsonify({
            "message": "Driver account is inactive."
        }), 403

    data = request.get_json(silent=True) or {}

    current_password = str(data.get("current_password", ""))
    new_password = str(data.get("new_password", ""))
    confirm_password = str(data.get("confirm_password", ""))

    # Validate required fields
    if not current_password or not new_password or not confirm_password:
        return jsonify({
            "message": "All password fields are required."
        }), 400

    # Verify current password
    if not bcrypt.check_password_hash(
        driver.password_hash, current_password
    ):
        return jsonify({
            "message": "Current password is incorrect."
        }), 400

    # Validate new password
    if len(new_password) < 8:
        return jsonify({
            "message": "New password must contain at least 8 characters."
        }), 400

    if new_password != confirm_password:
        return jsonify({
            "message": "New password and confirm password do not match."
        }), 400

    if current_password == new_password:
        return jsonify({
            "message": "New password must be different from current password."
        }), 400

    try:
        driver.password_hash = bcrypt.generate_password_hash(
            new_password
        ).decode("utf-8")

        db.session.commit()

        return jsonify({
            "message": "Password changed successfully."
        }), 200

    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Driver password change failed")

        return jsonify({
            "message": "Database error while changing password."
        }), 500
# =====================================================
# 9. GET DRIVER PROFILE API
# =====================================================

@app.put("/api/driver/profile")
@jwt_required()
def update_driver_profile():

    driver = get_current_driver()

    if not driver:
        return jsonify({
            "message": "Driver not found."
        }), 404

    if not driver.is_active or driver.is_deleted:
        return jsonify({
            "message": "Driver account is inactive."
        }), 403

    data = request.get_json(silent=True) or {}

    name = data.get("name")
    email = data.get("email")
    phone = data.get("phone")

    if not name or not email or not phone:
        return jsonify({
            "message": "Name, email and phone are required."
        }), 400

    name = str(name).strip()
    email = str(email).strip().lower()
    phone = str(phone).strip()

    if not name or not email or not phone:
        return jsonify({
            "message": "Fields cannot be empty."
        }), 400

    if "@" not in email or "." not in email:
        return jsonify({
            "message": "Enter a valid email address."
        }), 400

    try:

        existing_email = Driver.query.filter(
            Driver.email == email,
            Driver.id != driver.id
        ).first()

        if existing_email:
            return jsonify({
                "message": "Email is already registered."
            }), 409

        existing_phone = Driver.query.filter(
            Driver.phone == phone,
            Driver.id != driver.id
        ).first()

        if existing_phone:
            return jsonify({
                "message": "Phone number is already registered."
            }), 409

        driver.name = name
        driver.email = email
        driver.phone = phone

        db.session.commit()

        return jsonify({
            "message": "Driver profile updated successfully.",
            "driver": {
                "id": driver.id,
                "name": driver.name,
                "email": driver.email,
                "phone": driver.phone,
                "created_at": (
                    driver.created_at.isoformat()
                    if driver.created_at else None
                )
            }
        }), 200

    except SQLAlchemyError:

        db.session.rollback()

        app.logger.exception("Driver profile update failed")

        return jsonify({
            "message": "Database error while updating profile."
        }), 500


@app.get("/api/uploads/<path:filename>")
def get_uploaded_file(filename):

    return send_from_directory(
        app.config["UPLOAD_FOLDER"],
        filename
    )

@app.post("/api/driver/profile/photo")
@jwt_required()
def upload_driver_profile_photo():

    driver = get_current_driver()

    if not driver:
        return jsonify({
            "message": "Driver not found."
        }), 404

    if not driver.is_active or driver.is_deleted:
        return jsonify({
            "message": "Driver account is inactive."
        }), 403

    if "profile_image" not in request.files:
        return jsonify({
            "message": "Please select a profile image."
        }), 400

    file = request.files["profile_image"]

    if file.filename == "":
        return jsonify({
            "message": "No image selected."
        }), 400

    allowed_extensions = {"png", "jpg", "jpeg", "webp"}

    filename = secure_filename(file.filename or "")

    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""

    if extension not in allowed_extensions:
        return jsonify({
            "message": "Only PNG, JPG, JPEG and WEBP images are allowed."
        }), 400

    if file.mimetype not in {
        "image/png",
        "image/jpeg",
        "image/webp"
    }:
        return jsonify({
            "message": "Invalid image file."
        }), 400

    file_path: Optional[str] = None
    try:

        upload_folder = app.config["UPLOAD_FOLDER"]

        os.makedirs(upload_folder, exist_ok=True)

        new_filename = (
            f"driver_{driver.id}_{uuid.uuid4().hex}.{extension}"
        )

        file_path = os.path.join(upload_folder, new_filename)

        file.save(file_path)

        old_filename = driver.profile_image

        driver.profile_image = new_filename

        db.session.commit()

        # Delete previous profile image after successful update
        if old_filename:
            old_path = os.path.join(upload_folder, old_filename)

            if os.path.isfile(old_path):
                os.remove(old_path)

        return jsonify({
            "message": "Profile photo uploaded successfully.",
            "profile_image": new_filename,
            "image_url": (
                request.host_url.rstrip("/")
                + "/api/uploads/"
                + new_filename
            )
        }), 200

    except SQLAlchemyError:

        db.session.rollback()

        if file_path and os.path.isfile(file_path):
            os.remove(file_path)

        app.logger.exception("Profile photo upload failed")

        return jsonify({
            "message": "Database error while uploading profile photo."
        }), 500

    except OSError:

        db.session.rollback()

        app.logger.exception("Profile photo file operation failed")

        return jsonify({
            "message": "Unable to save profile photo."
        }), 500
# =====================================================
# PASSENGER PROFILE API
# =====================================================

@app.get("/api/passenger/profile")
@jwt_required()
def passenger_profile():

    passenger_id = get_jwt_identity()

    passenger = db.session.get(Passenger, int(passenger_id))

    if not passenger:
        return jsonify({
            "message": "Passenger not found."
        }), 404

    return jsonify({
        "passenger": {
            "id": passenger.id,
            "name": passenger.name,
            "phone": passenger.phone,
            "email": passenger.email,
            "created_at": (
                passenger.created_at.isoformat()
                if passenger.created_at else None
            )
        }
    }), 200

# =====================================================
# 10. UPDATE DRIVER PROFILE API
# =====================================================

@app.put("/api/driver/profile")
@jwt_required()
def update_profile():
    driver = get_current_driver()

    if not driver:
        return jsonify({"message": "Driver not found."}), 404

    vehicle = driver.vehicle or Vehicle(driver_id=driver.id)

    vehicle.vehicle_type = request.form.get(
        "vehicle_type", vehicle.vehicle_type
    )
    vehicle.number_plate = request.form.get(
        "number_plate", vehicle.number_plate
    )

    try:
        license_image = upload_file(
            request.files.get("license_image"),
            f"license_{driver.id}"
        )
        vehicle_image = upload_file(
            request.files.get("vehicle_image"),
            f"vehicle_{driver.id}"
        )

        if license_image:
            vehicle.license_image = license_image
        if vehicle_image:
            vehicle.vehicle_image = vehicle_image

        db.session.add(vehicle)
        db.session.commit()

        return jsonify({
            "message": "Profile updated successfully.",
            "driver": driver_json(driver)
        }), 200

    except ValueError as error:
        db.session.rollback()
        return jsonify({"message": str(error)}), 400

    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Profile update failed")
        return jsonify({
            "message": "Database error while updating profile."
        }), 500

# =====================================================
# PASSENGER UPDATE PROFILE API
# =====================================================

@app.put("/api/passenger/profile")
@jwt_required()
def update_passenger_profile():

    passenger_id = get_jwt_identity()
    passenger = db.session.get(Passenger, int(passenger_id))

    if not passenger:
        return jsonify({
            "message": "Passenger not found."
        }), 404

    data = request.get_json()

    if not data:
        return jsonify({
            "message": "Request body is required."
        }), 400

    name = data.get("name", passenger.name)
    phone = data.get("phone", passenger.phone)
    email = data.get("email", passenger.email)

    if not all([name, phone, email]):
        return jsonify({
            "message": "Name, phone and email cannot be empty."
        }), 400

    name = name.strip()
    phone = phone.strip()
    email = email.strip().lower()

    if not name or not phone or not email:
        return jsonify({
            "message": "Name, phone and email cannot be empty."
        }), 400

    try:
        existing_passenger = Passenger.query.filter(
            Passenger.id != passenger.id,
            db.or_(
                Passenger.email == email,
                Passenger.phone == phone
            )
        ).first()

        if existing_passenger:
            return jsonify({
                "message": "Email or phone number already registered."
            }), 409

        passenger.name = name
        passenger.phone = phone
        passenger.email = email

        db.session.commit()

        return jsonify({
            "message": "Passenger profile updated successfully.",
            "passenger": {
                "id": passenger.id,
                "name": passenger.name,
                "phone": passenger.phone,
                "email": passenger.email,
                "created_at": (
                    passenger.created_at.isoformat()
                    if passenger.created_at else None
                )
            }
        }), 200

    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Passenger profile update failed")

        return jsonify({
            "message": "Database error while updating passenger profile."
        }), 500

    # =====================================================
# PASSENGER CHANGE PASSWORD API
# =====================================================

@app.put("/api/passenger/change-password")
@jwt_required()
def passenger_change_password():

    passenger_id = get_jwt_identity()
    passenger = db.session.get(Passenger, int(passenger_id))

    if not passenger:
        return jsonify({
            "message": "Passenger not found."
        }), 404

    data = request.get_json()

    if not data:
        return jsonify({
            "message": "Request body is required."
        }), 400

    current_password = data.get("current_password", "")
    new_password = data.get("new_password", "")

    if not current_password or not new_password:
        return jsonify({
            "message": "Current password and new password are required."
        }), 400

    if not bcrypt.check_password_hash(
        passenger.password_hash, current_password
    ):
        return jsonify({
            "message": "Current password is incorrect."
        }), 401

    if len(new_password) < 8:
        return jsonify({
            "message": "New password must contain at least 8 characters."
        }), 400

    if current_password == new_password:
        return jsonify({
            "message": "New password must be different from current password."
        }), 400

    try:
        passenger.password_hash = bcrypt.generate_password_hash(
            new_password
        ).decode("utf-8")

        db.session.commit()

        return jsonify({
            "message": "Passenger password changed successfully."
        }), 200

    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Passenger password change failed")

        return jsonify({
            "message": "Database error while changing password."
        }), 500
    
# =====================================================
# 11. FORGOT PASSWORD - SEND EMAIL OTP
# =====================================================

@app.post("/api/driver/forgot-password")
def forgot_password():
    data = request.get_json(silent=True) or {}
    email = str(data.get("email", "")).strip().lower()

    if not email:
        return jsonify({"message": "Email address is required."}), 400

    generic_message = (
        "If this email is registered, a password reset OTP will be sent."
    )

    driver = Driver.query.filter_by(email=email).first()
    if not driver:
        return jsonify({"message": generic_message}), 200

    now = utc_now_naive()
    existing_otp = PasswordResetOTP.query.filter_by(
        driver_id=driver.id
    ).first()

    if existing_otp and existing_otp.created_at > now - timedelta(seconds=60):
        return jsonify({"message": generic_message}), 200

    otp = f"{secrets.randbelow(1_000_000):06d}"

    try:
        if existing_otp:
            db.session.delete(existing_otp)
            db.session.flush()

        otp_record = PasswordResetOTP(
            driver_id=driver.id,
            otp_hash=bcrypt.generate_password_hash(otp).decode("utf-8"),
            expires_at=now + timedelta(minutes=5),
            attempts=0,
            created_at=now
        )
        db.session.add(otp_record)
        db.session.commit()

        try:
            send_reset_otp_email(driver.email, otp)
        except Exception:
            db.session.delete(otp_record)
            db.session.commit()
            app.logger.exception("Could not send password reset OTP email")
            return jsonify({
                "message": "Unable to send OTP email. Check SMTP configuration."
            }), 503

        return jsonify({"message": generic_message}), 200

    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Could not create password reset OTP")
        return jsonify({
            "message": "Database error while requesting password reset."
        }), 500
# =====================================================
# PASSENGER FORGOT PASSWORD API
# =====================================================

@app.post("/api/passenger/forgot-password")
def passenger_forgot_password():

    data = request.get_json(silent=True) or {}
    email = str(data.get("email", "")).strip().lower()

    if not email:
        return jsonify({
            "message": "Email address is required."
        }), 400

    generic_message = (
        "If this email is registered, a password reset OTP will be sent."
    )

    passenger = Passenger.query.filter_by(email=email).first()

    if not passenger:
        return jsonify({
            "message": generic_message
        }), 200

    now = utc_now_naive()

    existing_otp = PassengerPasswordResetOTP.query.filter_by(
        passenger_id=passenger.id
    ).first()

    if existing_otp and existing_otp.created_at > now - timedelta(seconds=60):
        return jsonify({
            "message": generic_message
        }), 200

    otp = f"{secrets.randbelow(1_000_000):06d}"

    try:
        if existing_otp:
            db.session.delete(existing_otp)
            db.session.flush()

        otp_record = PassengerPasswordResetOTP(
            passenger_id=passenger.id,
            otp_hash=bcrypt.generate_password_hash(otp).decode("utf-8"),
            expires_at=now + timedelta(minutes=5),
            attempts=0,
            created_at=now
        )

        db.session.add(otp_record)
        db.session.commit()

        try:
            send_reset_otp_email(passenger.email, otp)

        except Exception:
            db.session.delete(otp_record)
            db.session.commit()

            app.logger.exception(
                "Could not send passenger password reset OTP email"
            )

            return jsonify({
                "message": "Unable to send OTP email. Check SMTP configuration."
            }), 503

        return jsonify({
            "message": generic_message
        }), 200

    except SQLAlchemyError:
        db.session.rollback()

        app.logger.exception(
            "Could not create passenger password reset OTP"
        )

        return jsonify({
            "message": "Database error while requesting password reset."
        }), 500

# =====================================================
# 12. RESET PASSWORD - VERIFY EMAIL OTP
# =====================================================

@app.post("/api/driver/reset-password")
def reset_password():
    data = request.get_json(silent=True) or {}

    email = str(data.get("email", "")).strip().lower()
    otp = str(data.get("otp", "")).strip()
    new_password = str(data.get("new_password", ""))

    if not all([email, otp, new_password]):
        return jsonify({
            "message": "Email, OTP and new password are required."
        }), 400

    if len(new_password) < 8:
        return jsonify({
            "message": "New password must be at least 8 characters."
        }), 400

    if not otp.isdigit() or len(otp) != 6:
        return jsonify({"message": "Invalid or expired OTP."}), 400

    driver = Driver.query.filter_by(email=email).first()
    if not driver:
        return jsonify({"message": "Invalid or expired OTP."}), 400

    otp_record = PasswordResetOTP.query.filter_by(
        driver_id=driver.id
    ).first()

    if not otp_record:
        return jsonify({"message": "Invalid or expired OTP."}), 400

    now = utc_now_naive()

    if otp_record.expires_at < now:
        db.session.delete(otp_record)
        db.session.commit()
        return jsonify({"message": "Invalid or expired OTP."}), 400

    if otp_record.attempts >= 5:
        db.session.delete(otp_record)
        db.session.commit()
        return jsonify({
            "message": "Too many incorrect OTP attempts. Request a new OTP."
        }), 429

    if not bcrypt.check_password_hash(otp_record.otp_hash, otp):
        otp_record.attempts += 1
        db.session.commit()
        return jsonify({"message": "Invalid or expired OTP."}), 400

    try:
        driver.password_hash = bcrypt.generate_password_hash(
            new_password
        ).decode("utf-8")

        db.session.delete(otp_record)
        db.session.commit()

        return jsonify({
            "message": "Password reset successful. Please log in with your new password."
        }), 200

    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Password reset failed")
        return jsonify({
            "message": "Database error while resetting password."
        }), 500
# =====================================================
# PASSENGER RESET PASSWORD API
# =====================================================

@app.post("/api/passenger/reset-password")
def passenger_reset_password():

    data = request.get_json(silent=True) or {}

    email = str(data.get("email", "")).strip().lower()
    otp = str(data.get("otp", "")).strip()
    new_password = str(data.get("new_password", ""))

    if not all([email, otp, new_password]):
        return jsonify({
            "message": "Email, OTP and new password are required."
        }), 400

    if len(new_password) < 8:
        return jsonify({
            "message": "New password must be at least 8 characters."
        }), 400

    if not otp.isdigit() or len(otp) != 6:
        return jsonify({
            "message": "Invalid or expired OTP."
        }), 400

    passenger = Passenger.query.filter_by(email=email).first()

    if not passenger:
        return jsonify({
            "message": "Invalid or expired OTP."
        }), 400

    otp_record = PassengerPasswordResetOTP.query.filter_by(
        passenger_id=passenger.id
    ).first()

    if not otp_record:
        return jsonify({
            "message": "Invalid or expired OTP."
        }), 400

    now = utc_now_naive()

    if otp_record.expires_at < now:
        db.session.delete(otp_record)
        db.session.commit()

        return jsonify({
            "message": "Invalid or expired OTP."
        }), 400

    if otp_record.attempts >= 5:
        db.session.delete(otp_record)
        db.session.commit()

        return jsonify({
            "message": "Too many incorrect OTP attempts. Request a new OTP."
        }), 429

    if not bcrypt.check_password_hash(otp_record.otp_hash, otp):
        otp_record.attempts += 1
        db.session.commit()

        return jsonify({
            "message": "Invalid or expired OTP."
        }), 400

    try:
        passenger.password_hash = bcrypt.generate_password_hash(
            new_password
        ).decode("utf-8")

        db.session.delete(otp_record)
        db.session.commit()

        return jsonify({
            "message": "Password reset successful. Please log in with your new password."
        }), 200

    except SQLAlchemyError:
        db.session.rollback()

        app.logger.exception("Passenger password reset failed")

        return jsonify({
            "message": "Database error while resetting password."
        }), 500

# =====================================================
# 13. SERVE UPLOADED FILES
# =====================================================

@app.get("/api/uploads/<path:filename>")
def uploaded_files(filename):
    return send_from_directory(app.config["UPLOAD_FOLDER"], filename)


# =====================================================
# 14. ADMIN DRIVERS API
# =====================================================

# =====================================================
# ADMIN PASSENGER MANAGEMENT
# =====================================================


# -----------------------------------------------------
# 5. SOFT DELETE PASSENGER
# -----------------------------------------------------

@app.delete("/api/admin/passengers/<int:passenger_id>")
@jwt_required()
def admin_delete_passenger(passenger_id):

    try:
        admin_id = get_jwt_identity()

        admin = db.session.get(Admin, int(admin_id))

        if not admin or not admin.is_active:
            return jsonify({
                "message": "Unauthorized admin request."
            }), 403

        passenger = db.session.get(
            Passenger,
            passenger_id
        )

        if not passenger:
            return jsonify({
                "message": "Passenger not found."
            }), 404

        if passenger.is_deleted:
            return jsonify({
                "message": "Passenger is already deleted."
            }), 409

        passenger.is_deleted = True
        passenger.is_active = False

        db.session.commit()

        return jsonify({
            "message": "Passenger deleted successfully.",
            "passenger_id": passenger.id,
            "is_active": passenger.is_active,
            "is_deleted": passenger.is_deleted
        }), 200

    except SQLAlchemyError:

        db.session.rollback()

        app.logger.exception(
            "Admin passenger deletion failed."
        )

        return jsonify({
            "message": "Database error while deleting passenger."
        }), 500

# -----------------------------------------------------
# 1. GET ALL PASSENGERS
# -----------------------------------------------------

@app.get("/api/admin/passengers")
@jwt_required()
def admin_passengers():

    try:
        admin_id = get_jwt_identity()

        admin = db.session.get(Admin, int(admin_id))

        if not admin or not admin.is_active:
            return jsonify({
                "message": "Unauthorized admin request."
            }), 403

        passengers = Passenger.query.filter_by(
            is_deleted=False
        ).order_by(
            Passenger.created_at.desc()
        ).all()

        return jsonify({
            "message": "Passengers retrieved successfully.",
            "total_passengers": len(passengers),
            "passengers": [
                {
                    "id": passenger.id,
                    "name": passenger.name,
                    "phone": passenger.phone,
                    "email": passenger.email,
                    "is_active": passenger.is_active,
                    "is_deleted": passenger.is_deleted,
                    "created_at": (
                        passenger.created_at.isoformat()
                        if passenger.created_at else None
                    )
                }
                for passenger in passengers
            ]
        }), 200

    except SQLAlchemyError:

        db.session.rollback()
        app.logger.exception(
            "Admin passenger retrieval failed."
        )

        return jsonify({
            "message": "Database error while retrieving passengers."
        }), 500


# -----------------------------------------------------
# 2. GET SINGLE PASSENGER BY ID
# -----------------------------------------------------

@app.get("/api/admin/passengers/<int:passenger_id>")
@jwt_required()
def admin_get_passenger(passenger_id):

    try:
        admin_id = get_jwt_identity()

        admin = db.session.get(Admin, int(admin_id))

        if not admin or not admin.is_active:
            return jsonify({
                "message": "Unauthorized admin request."
            }), 403

        passenger = Passenger.query.filter_by(
            id=passenger_id,
            is_deleted=False
        ).first()

        if not passenger:
            return jsonify({
                "message": "Passenger not found."
            }), 404

        return jsonify({
            "message": "Passenger details retrieved successfully.",
            "passenger": {
                "id": passenger.id,
                "name": passenger.name,
                "phone": passenger.phone,
                "email": passenger.email,
                "is_active": passenger.is_active,
                "is_deleted": passenger.is_deleted,
                "created_at": (
                    passenger.created_at.isoformat()
                    if passenger.created_at else None
                )
            }
        }), 200

    except SQLAlchemyError:

        db.session.rollback()
        app.logger.exception(
            "Admin single passenger retrieval failed."
        )

        return jsonify({
            "message": "Database error while retrieving passenger."
        }), 500

# -----------------------------------------------------
# 3. ACTIVATE PASSENGER
# -----------------------------------------------------

@app.put("/api/admin/passengers/<int:passenger_id>/activate")
@jwt_required()
def admin_activate_passenger(passenger_id):

    try:
        admin_id = get_jwt_identity()
        admin = db.session.get(Admin, int(admin_id))

        if not admin or not admin.is_active:
            return jsonify({
                "message": "Unauthorized admin request."
            }), 403

        passenger = db.session.get(Passenger, passenger_id)

        if not passenger or passenger.is_deleted:
            return jsonify({
                "message": "Passenger not found."
            }), 404

        passenger.is_active = True
        db.session.commit()

        return jsonify({
            "message": "Passenger activated successfully.",
            "passenger_id": passenger.id,
            "is_active": passenger.is_active
        }), 200

    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Passenger activation failed.")

        return jsonify({
            "message": "Database error while activating passenger."
        }), 500


# -----------------------------------------------------
# 4. DEACTIVATE PASSENGER
# -----------------------------------------------------

@app.put("/api/admin/passengers/<int:passenger_id>/deactivate")
@jwt_required()
def admin_deactivate_passenger(passenger_id):

    try:
        admin_id = get_jwt_identity()
        admin = db.session.get(Admin, int(admin_id))

        if not admin or not admin.is_active:
            return jsonify({
                "message": "Unauthorized admin request."
            }), 403

        passenger = db.session.get(Passenger, passenger_id)

        if not passenger or passenger.is_deleted:
            return jsonify({
                "message": "Passenger not found."
            }), 404

        passenger.is_active = False
        db.session.commit()

        return jsonify({
            "message": "Passenger deactivated successfully.",
            "passenger_id": passenger.id,
            "is_active": passenger.is_active
        }), 200

    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Passenger deactivation failed.")

        return jsonify({
            "message": "Database error while deactivating passenger."
        }), 500

# -----------------------------------------------------
# 5. SOFT DELETE DRIVER
# -----------------------------------------------------

@app.delete("/api/admin/drivers/<int:driver_id>")
@jwt_required()
def admin_delete_driver(driver_id):

    try:
        admin_id = get_jwt_identity()

        admin = db.session.get(Admin, int(admin_id))

        if not admin or not admin.is_active:
            return jsonify({
                "message": "Unauthorized admin request."
            }), 403

        driver = db.session.get(Driver, driver_id)

        if not driver:
            return jsonify({
                "message": "Driver not found."
            }), 404

        if driver.is_deleted:
            return jsonify({
                "message": "Driver is already deleted."
            }), 409

        # Soft delete
        driver.is_deleted = True
        driver.is_active = False

        db.session.commit()

        return jsonify({
            "message": "Driver deleted successfully.",
            "driver_id": driver.id,
            "is_active": driver.is_active,
            "is_deleted": driver.is_deleted
        }), 200

    except SQLAlchemyError:

        db.session.rollback()

        app.logger.exception(
            "Admin driver deletion failed."
        )

        return jsonify({
            "message": "Database error while deleting driver."
        }), 500


# -----------------------------------------------------
# 1. GET ALL DRIVERS
# -----------------------------------------------------

@app.get("/api/admin/drivers")
@jwt_required()
def admin_drivers():

    try:
        admin_id = get_jwt_identity()

        admin = db.session.get(Admin, int(admin_id))

        if not admin or not admin.is_active:
            return jsonify({
                "message": "Unauthorized admin request."
            }), 403

        drivers = Driver.query.filter_by(
    is_deleted=False
).order_by(
    Driver.created_at.desc()
).all()

        return jsonify({
            "message": "Drivers retrieved successfully.",
            "total_drivers": len(drivers),
            "drivers": [
                driver_json(driver)
                for driver in drivers
            ]
        }), 200

    except SQLAlchemyError:

        db.session.rollback()

        app.logger.exception(
            "Admin driver retrieval failed."
        )

        return jsonify({
            "message": "Database error while retrieving drivers."
        }), 500


# -----------------------------------------------------
# 2. GET SINGLE DRIVER BY ID
# -----------------------------------------------------

@app.get("/api/admin/drivers/<int:driver_id>")
@jwt_required()
def admin_get_driver(driver_id):
    try:
        admin_id = get_jwt_identity()

        admin = db.session.get(Admin, int(admin_id))

        if not admin or not admin.is_active:
            return jsonify({
                "message": "Unauthorized admin request."
            }), 403

        driver = db.session.get(Driver, driver_id)

        if not driver or driver.is_deleted:
            return jsonify({
                "message": "Driver not found."
            }), 404

        return jsonify({
            "message": "Driver details retrieved successfully.",
            "driver": driver_json(driver)
        }), 200

    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Admin single driver retrieval failed.")
        return jsonify({
            "message": "Database error while retrieving driver."
        }), 500
# =====================================================
# STAGE 8 - ADMIN BOOKING MANAGEMENT
# =====================================================

# -----------------------------------------------------
# 3. ADMIN UPDATE BOOKING STATUS
# -----------------------------------------------------

@app.put("/api/admin/bookings/<int:booking_id>/status")
@jwt_required()
def admin_update_booking_status(booking_id):

    try:
        admin_id = get_jwt_identity()

        admin = db.session.get(Admin, int(admin_id))

        if not admin or not admin.is_active:
            return jsonify({
                "message": "Unauthorized admin request."
            }), 403

        booking = db.session.get(Booking, booking_id)

        if not booking:
            return jsonify({
                "message": "Booking not found."
            }), 404

        data = request.get_json(silent=True) or {}

        new_status = data.get("status")

        if not isinstance(new_status, str):
            return jsonify({
                "message": "Booking status is required."
            }), 400

        new_status = new_status.strip().lower()

        allowed_statuses = [
            "pending",
            "accepted",
            "ongoing",
            "completed",
            "cancelled"
        ]

        if new_status not in allowed_statuses:
            return jsonify({
                "message": "Invalid booking status.",
                "allowed_statuses": allowed_statuses
            }), 400

        old_status = booking.status

        booking.status = new_status

        db.session.commit()

        return jsonify({
            "message": "Booking status updated successfully.",
            "booking_id": booking.id,
            "previous_status": old_status,
            "current_status": booking.status
        }), 200

    except SQLAlchemyError:

        db.session.rollback()

        app.logger.exception(
            "Admin booking status update failed."
        )

        return jsonify({
            "message": "Database error while updating booking status."
        }), 500
# -----------------------------------------------------
# 1. GET ALL BOOKINGS
# -----------------------------------------------------

@app.get("/api/admin/bookings")
@jwt_required()
def admin_get_all_bookings():

    try:
        admin_id = get_jwt_identity()

        admin = db.session.get(Admin, int(admin_id))

        if not admin or not admin.is_active:
            return jsonify({
                "message": "Unauthorized admin request."
            }), 403

        # Optional status filter
        status = request.args.get("status")

        query = Booking.query

        if status:
            allowed_statuses = [
                "pending",
                "accepted",
                "ongoing",
                "completed",
                "cancelled"
            ]

            status = status.lower().strip()

            if status not in allowed_statuses:
                return jsonify({
                    "message": "Invalid booking status.",
                    "allowed_statuses": allowed_statuses
                }), 400

            query = query.filter(
                Booking.status == status
            )

        bookings = query.order_by(
            Booking.created_at.desc()
        ).all()

        booking_list = []

        for booking in bookings:

            booking_list.append({
                "id": booking.id,
                "passenger_name": booking.passenger_name,
                "passenger_phone": booking.passenger_phone,
                "pickup_location": booking.pickup_location,
                "drop_location": booking.drop_location,
                "pickup_datetime": (
                    booking.pickup_datetime.isoformat()
                    if booking.pickup_datetime else None
                ),
                "vehicle_type": booking.vehicle_type,
                "estimated_fare": (
                    float(booking.estimated_fare)
                    if booking.estimated_fare is not None
                    else None
                ),
                "status": booking.status,
                "driver_id": booking.driver_id,
                "passenger_id": booking.passenger_id,
                "created_at": (
                    booking.created_at.isoformat()
                    if booking.created_at else None
                )
            })

        return jsonify({
            "message": "Bookings retrieved successfully.",
            "total_bookings": len(booking_list),
            "bookings": booking_list
        }), 200

    except SQLAlchemyError:

        db.session.rollback()

        app.logger.exception(
            "Admin booking retrieval failed."
        )

        return jsonify({
            "message": "Database error while retrieving bookings."
        }), 500


# -----------------------------------------------------
# 2. GET BOOKING BY ID
# -----------------------------------------------------

@app.get("/api/admin/bookings/<int:booking_id>")
@jwt_required()
def admin_get_booking(booking_id):

    try:
        admin_id = get_jwt_identity()

        admin = db.session.get(Admin, int(admin_id))

        if not admin or not admin.is_active:
            return jsonify({
                "message": "Unauthorized admin request."
            }), 403

        booking = db.session.get(
            Booking,
            booking_id
        )

        if not booking:
            return jsonify({
                "message": "Booking not found."
            }), 404

        return jsonify({
            "message": "Booking details retrieved successfully.",
            "booking": {
                "id": booking.id,
                "passenger_name": booking.passenger_name,
                "passenger_phone": booking.passenger_phone,
                "pickup_location": booking.pickup_location,
                "drop_location": booking.drop_location,
                "pickup_datetime": (
                    booking.pickup_datetime.isoformat()
                    if booking.pickup_datetime else None
                ),
                "vehicle_type": booking.vehicle_type,
                "estimated_fare": (
                    float(booking.estimated_fare)
                    if booking.estimated_fare is not None
                    else None
                ),
                "status": booking.status,
                "driver_id": booking.driver_id,
                "passenger_id": booking.passenger_id,
                "created_at": (
                    booking.created_at.isoformat()
                    if booking.created_at else None
                )
            }
        }), 200

    except SQLAlchemyError:

        db.session.rollback()

        app.logger.exception(
            "Admin booking details retrieval failed."
        )

        return jsonify({
            "message": "Database error while retrieving booking."
        }), 500

    # =====================================================
# STAGE 9 - ADMIN REPORTS & ANALYTICS
# =====================================================

# -----------------------------------------------------
# 1. REVENUE REPORT
# -----------------------------------------------------

@app.get("/api/admin/reports/revenue")
@jwt_required()
def admin_revenue_report():

    try:
        admin_id = get_jwt_identity()
        admin = db.session.get(Admin, int(admin_id))

        if not admin or not admin.is_active:
            return jsonify({
                "message": "Unauthorized admin request."
            }), 403

        total_revenue = db.session.query(
            db.func.coalesce(
                db.func.sum(Booking.estimated_fare), 0
            )
        ).filter(
            Booking.status == "completed"
        ).scalar()

        completed_bookings = Booking.query.filter_by(
            status="completed"
        ).count()

        return jsonify({
            "message": "Revenue report generated successfully.",
            "total_revenue": float(total_revenue),
            "completed_bookings": completed_bookings,
            "currency": "INR"
        }), 200

    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Revenue report failed.")

        return jsonify({
            "message": "Database error while generating revenue report."
        }), 500


# -----------------------------------------------------
# 2. MONTHLY BOOKING REPORT
# -----------------------------------------------------

@app.get("/api/admin/reports/monthly-bookings")
@jwt_required()
def admin_monthly_booking_report():

    try:
        admin_id = get_jwt_identity()
        admin = db.session.get(Admin, int(admin_id))

        if not admin or not admin.is_active:
            return jsonify({
                "message": "Unauthorized admin request."
            }), 403

        monthly_data = db.session.query(
            db.func.date_format(
                Booking.created_at, '%Y-%m'
            ).label("month"),
            db.func.count(Booking.id).label("total_bookings")
        ).group_by(
            db.func.date_format(
                Booking.created_at, '%Y-%m'
            )
        ).order_by(
            db.func.date_format(
                Booking.created_at, '%Y-%m'
            )
        ).all()

        return jsonify({
            "message": "Monthly booking report generated successfully.",
            "monthly_reports": [
                {
                    "month": row.month,
                    "total_bookings": row.total_bookings
                }
                for row in monthly_data
            ]
        }), 200

    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Monthly booking report failed.")

        return jsonify({
            "message": "Database error while generating monthly report."
        }), 500


# -----------------------------------------------------
# 3. DRIVER PERFORMANCE REPORT
# -----------------------------------------------------

@app.get("/api/admin/reports/driver-performance")
@jwt_required()
def admin_driver_performance():

    try:
        admin_id = get_jwt_identity()
        admin = db.session.get(Admin, int(admin_id))

        if not admin or not admin.is_active:
            return jsonify({
                "message": "Unauthorized admin request."
            }), 403

        drivers = Driver.query.filter_by(
            is_deleted=False
        ).all()

        reports = []

        for driver in drivers:

            bookings = Booking.query.filter_by(
                driver_id=driver.id
            ).all()

            completed = sum(
                1 for b in bookings
                if b.status == "completed"
            )

            reports.append({
                "driver_id": driver.id,
                "driver_name": driver.name,
                "total_bookings": len(bookings),
                "completed_bookings": completed,
                "is_active": driver.is_active
            })

        return jsonify({
            "message": "Driver performance report generated successfully.",
            "total_drivers": len(reports),
            "driver_reports": reports
        }), 200

    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Driver performance report failed.")

        return jsonify({
            "message": "Database error while generating driver report."
        }), 500


# -----------------------------------------------------
# 4. PASSENGER STATISTICS
# -----------------------------------------------------

@app.get("/api/admin/reports/passenger-statistics")
@jwt_required()
def admin_passenger_statistics():

    try:
        admin_id = get_jwt_identity()
        admin = db.session.get(Admin, int(admin_id))

        if not admin or not admin.is_active:
            return jsonify({
                "message": "Unauthorized admin request."
            }), 403

        passengers = Passenger.query.filter_by(
            is_deleted=False
        ).all()

        passenger_reports = []

        for passenger in passengers:

            total_bookings = Booking.query.filter_by(
                passenger_id=passenger.id
            ).count()

            passenger_reports.append({
                "passenger_id": passenger.id,
                "passenger_name": passenger.name,
                "email": passenger.email,
                "total_bookings": total_bookings,
                "is_active": passenger.is_active
            })

        return jsonify({
            "message": "Passenger statistics generated successfully.",
            "total_passengers": len(passenger_reports),
            "passenger_reports": passenger_reports
        }), 200

    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Passenger statistics failed.")

        return jsonify({
            "message": "Database error while generating passenger statistics."
        }), 500

    
# =====================================================
# END OF ADMIN DRIVERS API
# =====================================================
    
# =====================================================
# 15. ERROR HANDLERS
# =====================================================

@app.errorhandler(404)
def not_found(error):
    del error
    return jsonify({
        "message": "Requested API endpoint not found."
    }), 404


@app.errorhandler(413)
def file_too_large(error):
    del error
    return jsonify({
        "message": "File size exceeds the 10 MB limit."
    }), 413

# -----------------------------------------------------
# 3. ACTIVATE DRIVER
# -----------------------------------------------------

@app.put("/api/admin/drivers/<int:driver_id>/activate")
@jwt_required()
def admin_activate_driver(driver_id):

    try:
        admin_id = get_jwt_identity()
        admin = db.session.get(Admin, int(admin_id))

        if not admin or not admin.is_active:
            return jsonify({
                "message": "Unauthorized admin request."
            }), 403

        driver = db.session.get(Driver, driver_id)
        if not driver or driver.is_deleted:
            return jsonify({
        "message": "Driver not found."
    }), 404

        driver.is_active = True
        db.session.commit()

        return jsonify({
            "message": "Driver activated successfully.",
            "driver_id": driver.id,
            "is_active": driver.is_active
        }), 200

    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Driver activation failed.")

        return jsonify({
            "message": "Database error while activating driver."
        }), 500


# -----------------------------------------------------
# 4. DEACTIVATE DRIVER
# -----------------------------------------------------

@app.put("/api/admin/drivers/<int:driver_id>/deactivate")
@jwt_required()
def admin_deactivate_driver(driver_id):

    try:
        admin_id = get_jwt_identity()
        admin = db.session.get(Admin, int(admin_id))

        if not admin or not admin.is_active:
            return jsonify({
                "message": "Unauthorized admin request."
            }), 403

        driver = db.session.get(Driver, driver_id)

        if not driver:
            return jsonify({
                "message": "Driver not found."
            }), 404

        driver.is_active = False
        db.session.commit()

        return jsonify({
            "message": "Driver deactivated successfully.",
            "driver_id": driver.id,
            "is_active": driver.is_active
        }), 200

    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Driver deactivation failed.")

        return jsonify({
            "message": "Database error while deactivating driver."
        }), 500

# =====================================================
# 16. DATABASE INITIALIZATION
# =====================================================

def initialize_database():
    with app.app_context():
        db.create_all()
        ensure_default_pricing_rates()
        app.logger.info("Database tables initialized successfully.")



# =====================================================
# DRIVER DASHBOARD API
# =====================================================

# =====================================================
# DRIVER DASHBOARD API
# =====================================================

@app.get("/api/driver/dashboard")
@jwt_required()
@approved_driver_required
def driver_dashboard():
    driver = get_current_driver()

    if not driver:
        return jsonify({
            "message": "Driver not found."
        }), 404

    try:
        vehicle = driver.vehicle

        # Booking Statistics
        booking_counts = db.session.query(
            Booking.status,
            db.func.count(Booking.id)
        ).filter_by(
            driver_id=driver.id
        ).group_by(
            Booking.status
        ).all()

        counts = {
            status.lower(): total
            for status, total in booking_counts
        }

        total_bookings = sum(counts.values())

        # Recent 5 Bookings
        recent_bookings = Booking.query.filter_by(
            driver_id=driver.id
        ).order_by(
            Booking.created_at.desc()
        ).limit(5).all()
        active_booking = Booking.query.filter(
            Booking.driver_id == driver.id,
            Booking.status.in_(("accepted", "ongoing"))
        ).order_by(
            Booking.created_at.desc()
        ).first()

        recent_bookings_data = []

        for booking in recent_bookings:

            recent_bookings_data.append({
                "id": booking.id,
                "passenger_name": booking.passenger_name,
                "passenger_phone": booking.passenger_phone,
                "pickup_location": booking.pickup_location,
                "drop_location": booking.drop_location,
                "pickup_datetime": (
                    booking.pickup_datetime.isoformat()
                    if booking.pickup_datetime else None
                ),
                "vehicle_type": booking.vehicle_type,
                "estimated_fare": (
                    float(booking.estimated_fare)
                    if booking.estimated_fare is not None else 0
                ),
                "status": booking.status,
                "created_at": (
                    booking.created_at.isoformat()
                    if booking.created_at else None
                )
            })

        return jsonify({

            "message": "Driver dashboard loaded successfully.",

            "driver": {
                "id": driver.id,
                "name": driver.name,
                "email": driver.email,
                "phone": driver.phone,
                "profile_image": driver.profile_image,
                "created_at": (
                    driver.created_at.isoformat()
                    if driver.created_at else None
                )
            },

            "vehicle": {
                "vehicle_type": vehicle.vehicle_type,
                "number_plate": vehicle.number_plate,
                "license_image": vehicle.license_image,
                "vehicle_image": vehicle.vehicle_image
            } if vehicle else None,

            "booking_statistics": {
                "total_bookings": total_bookings,
                "pending_bookings": counts.get("pending", 0),
                "accepted_bookings": counts.get("accepted", 0),
                "ongoing_bookings": counts.get("ongoing", 0),
                "completed_bookings": counts.get("completed", 0),
                "cancelled_bookings": counts.get("cancelled", 0)
            },

            "recent_bookings": recent_bookings_data,
            "active_booking": ({
                "id": active_booking.id,
                "passenger_name": active_booking.passenger_name,
                "pickup_location": active_booking.pickup_location,
                "drop_location": active_booking.drop_location,
                "status": active_booking.status
            } if active_booking else None)

        }), 200

    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Driver dashboard loading failed")

        return jsonify({
            "message": "Database error while loading driver dashboard."
        }), 500

# =====================================================
# ADMIN DASHBOARD API
# =====================================================

@app.get("/api/admin/dashboard")
@jwt_required()
def admin_dashboard():

    admin_id = get_jwt_identity()

    try:
        admin = db.session.get(Admin, int(admin_id))
    except (TypeError, ValueError):
        return jsonify({
            "message": "Invalid admin identity."
        }), 401

    if not admin:
        return jsonify({
            "message": "Admin not found."
        }), 404

    if not admin.is_active:
        return jsonify({
            "message": "Admin account is inactive."
        }), 403

    try:
        total_drivers = Driver.query.filter_by(
            is_deleted=False
        ).count()

        total_passengers = Passenger.query.filter_by(
            is_deleted=False
        ).count()
        total_bookings = Booking.query.filter_by(
            
        ).count()

        total_admins = Admin.query.filter_by(
            is_active=True
        ).count()

        booking_counts = db.session.query(
            Booking.status,
            db.func.count(Booking.id)
        ).group_by(
            Booking.status
        ).all()

        counts = {
            status.lower(): total
            for status, total in booking_counts
        }
        application_counts = db.session.query(
            DriverApplication.status,
            db.func.count(DriverApplication.id)
        ).group_by(DriverApplication.status).all()
        applications_by_status = {
            status.upper(): total
            for status, total in application_counts
        }
        complaint_counts = db.session.query(
            CustomerComplaint.status,
            db.func.count(CustomerComplaint.id)
        ).group_by(CustomerComplaint.status).all()
        complaints_by_status = {
            status.upper(): total
            for status, total in complaint_counts
        }

        return jsonify({
            "message": "Admin dashboard loaded successfully.",

            "admin": {
                "id": admin.id,
                "name": admin.name,
                "email": admin.email,
                "role": admin.role
            },

            "platform_statistics": {
                "total_drivers": total_drivers,
                "total_passengers": total_passengers,
                "total_bookings": total_bookings,
                "total_active_admins": total_admins
            },

            "booking_statistics": {
                "pending_bookings": counts.get("pending", 0),
                "accepted_bookings": counts.get("accepted", 0),
                "ongoing_bookings": counts.get("ongoing", 0),
                "active_bookings": (
                    counts.get("accepted", 0) + counts.get("ongoing", 0)
                ),
                "completed_bookings": counts.get("completed", 0),
                "cancelled_bookings": counts.get("cancelled", 0)
            },

            "driver_application_statistics": {
                "pending_applications": applications_by_status.get("PENDING", 0),
                "approved_applications": applications_by_status.get("APPROVED", 0),
                "rejected_applications": applications_by_status.get("REJECTED", 0)
            },

            "complaint_statistics": {
                "total_complaints": sum(complaints_by_status.values()),
                "open_complaints": complaints_by_status.get("OPEN", 0),
                "in_review_complaints": complaints_by_status.get("IN_REVIEW", 0),
                "resolved_complaints": complaints_by_status.get("RESOLVED", 0),
                "closed_complaints": complaints_by_status.get("CLOSED", 0)
            }

        }), 200

    except SQLAlchemyError:
        db.session.rollback()

        app.logger.exception(
            "Admin dashboard loading failed"
        )

        return jsonify({
            "message": "Database error while loading admin dashboard."
        }), 500


@app.get("/api/admin/complaints")
@jwt_required()
def admin_list_complaints():
    if not current_admin():
        return jsonify({"message": "Unauthorized admin request."}), 403

    status = request.args.get("status", "").strip().upper()
    allowed_statuses = {"OPEN", "IN_REVIEW", "RESOLVED", "CLOSED"}
    if status and status not in allowed_statuses:
        return jsonify({"message": "Invalid complaint status filter."}), 400
    try:
        limit = int(request.args.get("limit", "100"))
        offset = int(request.args.get("offset", "0"))
    except ValueError:
        return jsonify({"message": "Limit and offset must be integers."}), 400
    if limit < 1 or limit > 100 or offset < 0:
        return jsonify({"message": "Invalid complaint pagination values."}), 400

    query = CustomerComplaint.query.join(Passenger)
    if status:
        query = query.filter(CustomerComplaint.status == status)
    try:
        total = query.count()
        complaints = query.order_by(
            CustomerComplaint.created_at.desc()
        ).limit(limit).offset(offset).all()
        return jsonify({
            "total": total,
            "limit": limit,
            "offset": offset,
            "complaints": [
                complaint_json(complaint, include_customer=True)
                for complaint in complaints
            ]
        }), 200
    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Admin complaint list loading failed")
        return jsonify({
            "message": "Database error while loading customer complaints."
        }), 500


@app.put("/api/admin/complaints/<int:complaint_id>/status")
@jwt_required()
def admin_update_complaint_status(complaint_id):
    admin = current_admin()
    if not admin:
        return jsonify({"message": "Unauthorized admin request."}), 403

    data = request.get_json(silent=True) or {}
    status = str(data.get("status", "")).strip().upper()
    resolution = str(data.get("resolution", "")).strip()
    allowed_statuses = {"OPEN", "IN_REVIEW", "RESOLVED", "CLOSED"}
    if status not in allowed_statuses:
        return jsonify({"message": "Select a valid complaint status."}), 400
    if len(resolution) > 4000:
        return jsonify({"message": "Resolution note is too long."}), 400

    try:
        complaint = db.session.get(CustomerComplaint, complaint_id)
        if not complaint:
            return jsonify({"message": "Customer complaint not found."}), 404

        complaint.status = status
        complaint.resolution = resolution or None
        complaint.reviewed_by_admin_id = admin.id
        complaint.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
        db.session.commit()
        return jsonify({
            "message": "Complaint status updated.",
            "complaint": complaint_json(complaint, include_customer=True)
        }), 200
    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Admin complaint status update failed")
        return jsonify({
            "message": "Database error while updating complaint status."
        }), 500


# =====================================================
# GET DRIVER VEHICLE API
# =====================================================

@app.get("/api/driver/vehicle")
@jwt_required()
def get_driver_vehicle():

    driver = get_current_driver()

    if not driver:
        return jsonify({
            "message": "Driver not found."
        }), 404

    vehicle = driver.vehicle

    if not vehicle:
        return jsonify({
            "message": "No vehicle details found.",
            "vehicle": None
        }), 404

    return jsonify({
        "message": "Vehicle details retrieved successfully.",
        "vehicle": {
            "vehicle_type": vehicle.vehicle_type,
            "number_plate": vehicle.number_plate,
            "license_image": vehicle.license_image,
            "vehicle_image": vehicle.vehicle_image
        }
    }), 200
    
# =====================================================
# RIDE PRICING API
# =====================================================

def create_server_ride_quote(origin_place_id, destination_place_id,
                             vehicle_type, passenger_count):
    route = get_route(
        origin_place_id,
        destination_place_id,
        os.getenv("GOOGLE_MAPS_SERVER_API_KEY")
    )
    distance_km = billable_distance_km(route["distance_meters"])
    tier = rate_tier_for(distance_km)
    vehicle_group = vehicle_group_for(vehicle_type)
    rate = RidePricingRate.query.filter_by(
        vehicle_group=vehicle_group,
        tier_key=tier["key"]
    ).first()
    if not rate:
        raise LocationServiceError(
            "The fare for this vehicle and distance is not configured.",
            status_code=503
        )
    fare = calculate_fare(
        distance_meters=route["distance_meters"],
        vehicle_category=vehicle_type,
        passenger_count=passenger_count,
        rate=rate.rate_per_km_person
    )
    return {
        **route,
        "origin_place_id": origin_place_id,
        "destination_place_id": destination_place_id,
        **fare,
    }


@app.get("/api/places/autocomplete")
@jwt_required()
def places_autocomplete():
    if get_jwt().get("role") != "passenger" or not get_current_passenger():
        return jsonify({"message": "An active customer account is required."}), 403
    try:
        suggestions = autocomplete_locations(
            request.args.get("input", ""),
            os.getenv("GOOGLE_MAPS_SERVER_API_KEY")
        )
        return jsonify({"suggestions": suggestions}), 200
    except LocationServiceError as error:
        return jsonify({"message": str(error)}), error.status_code


@app.post("/api/pricing/quote")
@jwt_required()
def quote_ride_fare():
    if get_jwt().get("role") != "passenger" or not get_current_passenger():
        return jsonify({"message": "An active customer account is required."}), 403
    data = request.get_json(silent=True) or {}
    passenger_count = data.get("passenger_count")
    if isinstance(passenger_count, bool) or not isinstance(passenger_count, int):
        return jsonify({"message": "Passenger count must be a whole number."}), 400
    try:
        quote = create_server_ride_quote(
            data.get("origin_place_id"),
            data.get("destination_place_id"),
            data.get("vehicle_type"),
            passenger_count
        )
        return jsonify({"quote": quote}), 200
    except (FareInputError, LocationServiceError) as error:
        status = (
            error.status_code
            if isinstance(error, LocationServiceError) else 400
        )
        return jsonify({"message": str(error)}), status
    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Ride fare quote retrieval failed.")
        return jsonify({
            "message": "Ride pricing is currently unavailable."
        }), 500


def pricing_rates_payload():
    ensure_default_pricing_rates()
    rows = RidePricingRate.query.all()
    rates = [{
        "id": row.id,
        "vehicle_group": row.vehicle_group,
        "tier_key": row.tier_key,
        "min_distance_km": row.min_distance_km,
        "max_distance_km": row.max_distance_km,
        "rate_per_km_person": format(
            Decimal(str(row.rate_per_km_person)), ".2f"
        ),
        "updated_at": row.updated_at.isoformat()
        if row.updated_at else None,
        "updated_by_admin_id": row.updated_by_admin_id
    } for row in rows]
    return {
        "currency": "INR",
        "commission_rate_percent": "5.00",
        "tiers": list(RATE_TIERS),
        "rates": rates,
        "vehicle_groups": [
            {"key": "bike", "label": "Bike"},
            {"key": "auto", "label": "Auto Rickshaw"},
            {
                "key": "car",
                "label": "Car (Sedan, Economy, Premium)"
            }
        ],
        "vehicle_categories": [{
            "key": category,
            "price_group": VEHICLE_GROUPS[category],
            "max_passengers": MAX_CUSTOMER_PASSENGERS[category]
        } for category in VEHICLE_CATEGORY_KEYS]
    }


@app.get("/api/pricing")
def public_ride_pricing():
    try:
        return jsonify(pricing_rates_payload()), 200
    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Public ride pricing retrieval failed.")
        return jsonify({
            "message": "Ride pricing is currently unavailable."
        }), 500


@app.get("/api/admin/pricing")
@jwt_required()
def admin_get_ride_pricing():
    if not current_admin():
        return jsonify({"message": "Unauthorized admin request."}), 403
    try:
        return jsonify(pricing_rates_payload()), 200
    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Admin ride pricing retrieval failed.")
        return jsonify({
            "message": "Ride pricing is currently unavailable."
        }), 500


@app.put("/api/admin/pricing")
@jwt_required()
def admin_update_ride_pricing():
    admin = current_admin()
    if not admin:
        return jsonify({"message": "Unauthorized admin request."}), 403

    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get("rates"), list):
        return jsonify({
            "message": "A complete pricing table is required."
        }), 400

    expected_keys = {
        (vehicle_group, tier["key"])
        for vehicle_group in DEFAULT_RATES
        for tier in RATE_TIERS
    }
    submitted = {}
    for item in data["rates"]:
        if not isinstance(item, dict):
            return jsonify({"message": "Each rate entry must be an object."}), 400
        key = (
            str(item.get("vehicle_group", "")).strip().lower(),
            str(item.get("tier_key", "")).strip()
        )
        if key not in expected_keys or key in submitted:
            return jsonify({
                "message": "The pricing table contains an unknown or duplicate rate."
            }), 400
        raw_rate = item.get("rate_per_km_person")
        if raw_rate is None or isinstance(raw_rate, bool):
            return jsonify({"message": "Enter a valid positive rate."}), 400
        try:
            rate = Decimal(str(raw_rate))
        except (InvalidOperation, TypeError, ValueError):
            return jsonify({"message": "Enter a valid positive rate."}), 400
        if (
            not rate.is_finite()
            or rate <= 0
            or rate > Decimal("10000")
            or rate != rate.quantize(Decimal("0.01"))
        ):
            return jsonify({
                "message": "Rates must be greater than ₹0 and at most ₹10,000, with up to two decimals."
            }), 400
        submitted[key] = rate

    if set(submitted) != expected_keys:
        return jsonify({
            "message": "Submit every vehicle and distance-band rate."
        }), 400

    try:
        rows = {
            (row.vehicle_group, row.tier_key): row
            for row in RidePricingRate.query.with_for_update().all()
        }
        for vehicle_group in DEFAULT_RATES:
            for tier in RATE_TIERS:
                key = (vehicle_group, tier["key"])
                row = rows.get(key)
                if not row:
                    row = RidePricingRate(
                        vehicle_group=vehicle_group,
                        tier_key=tier["key"],
                        min_distance_km=tier["min_km"],
                        max_distance_km=tier["max_km"]
                    )
                    db.session.add(row)
                row.rate_per_km_person = submitted[key]
                row.updated_by_admin_id = admin.id
        db.session.commit()
        return jsonify({
            "message": "Ride pricing has been saved.",
            **pricing_rates_payload()
        }), 200
    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Admin ride pricing update failed.")
        return jsonify({
            "message": "Database error while saving ride pricing."
        }), 500


# =====================================================
# PASSENGER CREATE BOOKING API
# =====================================================

@app.post("/api/bookings")
@jwt_required()
def create_booking():

    passenger_id = get_jwt_identity()

    passenger = db.session.get(
        Passenger,
        int(passenger_id)
    )

    if not passenger:
        return jsonify({
            "message": "Passenger not found."
        }), 404

    data = request.get_json(silent=True) or {}

    vehicle_type = str(
        data.get("vehicle_type", "")
    ).strip().lower()

    pickup_datetime = data.get("pickup_datetime")
    origin_place_id = data.get("origin_place_id")
    destination_place_id = data.get("destination_place_id")
    passenger_count = data.get("passenger_count")

    if not all([
        vehicle_type,
        pickup_datetime,
        origin_place_id,
        destination_place_id
    ]):
        return jsonify({
            "message": (
                "Choose pickup and destination from location suggestions, "
                "and provide a vehicle and pickup time."
            )
        }), 400
    if vehicle_type not in VEHICLE_CATEGORY_KEYS:
        return jsonify({"message": "Choose a supported vehicle category."}), 400
    if isinstance(passenger_count, bool) or not isinstance(passenger_count, int):
        return jsonify({"message": "Passenger count must be a whole number."}), 400

    try:
        pickup_time = datetime.fromisoformat(
            str(pickup_datetime).replace("Z", "+00:00")
        )
        quote = create_server_ride_quote(
            origin_place_id,
            destination_place_id,
            vehicle_type,
            passenger_count
        )

        booking = Booking()
        booking.passenger_id = passenger.id
        booking.passenger_name = passenger.name
        booking.passenger_phone = passenger.phone
        booking.pickup_location = quote["pickup_location"]
        booking.drop_location = quote["drop_location"]
        booking.pickup_datetime = pickup_time
        booking.vehicle_type = vehicle_type
        booking.estimated_fare = Decimal(quote["fare"])
        booking.status = "pending"

        db.session.add(booking)
        db.session.flush()
        db.session.add(BookingFareSnapshot(
            booking_id=booking.id,
            origin_place_id=quote["origin_place_id"],
            destination_place_id=quote["destination_place_id"],
            distance_meters=quote["distance_meters"],
            billable_distance_km=quote["distance_km"],
            passenger_count=quote["passenger_count"],
            tier_key=quote["tier_key"],
            rate_per_km_person=Decimal(quote["rate_per_km_per_person"]),
            platform_commission=Decimal(quote["platform_commission"]),
            driver_share=Decimal(quote["driver_share"])
        ))
        db.session.commit()

        return jsonify({
            "message": "Booking created successfully.",
            "fare": quote,
            "booking": {
                "id": booking.id,
                "passenger_id": booking.passenger_id,
                "passenger_name": booking.passenger_name,
                "passenger_phone": booking.passenger_phone,
                "pickup_location": booking.pickup_location,
                "drop_location": booking.drop_location,
                "pickup_datetime": booking.pickup_datetime.isoformat(),
                "vehicle_type": booking.vehicle_type,
                "estimated_fare": (
                    float(booking.estimated_fare)
                    if booking.estimated_fare is not None else None
                ),
                "status": booking.status,
                "driver_id": booking.driver_id
            }
        }), 201

    except (FareInputError, LocationServiceError) as error:
        db.session.rollback()
        status = (
            error.status_code
            if isinstance(error, LocationServiceError) else 400
        )
        return jsonify({"message": str(error)}), status
    except (ValueError, TypeError):
        db.session.rollback()

        return jsonify({
            "message": "Invalid booking date or time."
        }), 400

    except SQLAlchemyError:
        db.session.rollback()

        app.logger.exception("Booking creation failed")

        return jsonify({
            "message": "Database error while creating booking."
        }), 500

# =====================================================
# GET AVAILABLE BOOKINGS API
# =====================================================

@app.get("/api/driver/available-bookings")
@jwt_required()
@approved_driver_required
def available_bookings():

    driver = get_current_driver()

    if not driver:
        return jsonify({
            "message": "Driver not found."
        }), 404

    rejected_booking_ids = db.session.query(
        BookingRejection.booking_id
    ).filter_by(
        driver_id=driver.id
    )

    application = DriverApplication.query.filter_by(
        driver_id=driver.id,
        status="APPROVED"
    ).first()
    vehicle_capacities = {
        "bike": {"bike": 1},
        "auto rickshaw": {"auto": 4},
        "auto": {"auto": 4},
        "car": {"sedan": 4},
        "sedan": {"sedan": 4},
        "economy": {"economy": 6},
        "premium": {"premium": 6},
    }
    compatible_capacities = vehicle_capacities.get(
        (application.vehicle_category if application else "").strip().lower(),
        {}
    )
    bookings = Booking.query.filter(
        Booking.status == "pending",
        Booking.driver_id.is_(None),
        Booking.vehicle_type.in_(compatible_capacities.keys()),
        ~Booking.id.in_(rejected_booking_ids)
    ).order_by(
        Booking.created_at.desc()
    ).all()
    bookings = [
        booking for booking in bookings
        if booking.fare_snapshot
        and booking.fare_snapshot.passenger_count <= compatible_capacities.get(
            booking.vehicle_type, 0
        )
    ]

    return jsonify({
        "message": "Available bookings retrieved successfully.",
        "total_bookings": len(bookings),
        "bookings": [
            {
                "id": booking.id,
                "passenger_name": booking.passenger_name,
                "passenger_phone": booking.passenger_phone,
                "pickup_location": booking.pickup_location,
                "drop_location": booking.drop_location,
                "pickup_datetime": booking.pickup_datetime.isoformat(),
                "vehicle_type": booking.vehicle_type,
                "estimated_fare": (
                    float(booking.estimated_fare)
                    if booking.estimated_fare is not None else None
                ),
                "passenger_count": booking.fare_snapshot.passenger_count,
                "distance_km": booking.fare_snapshot.billable_distance_km,
                "driver_share": format(
                    booking.fare_snapshot.driver_share, ".2f"
                ),
                "status": booking.status
            }
            for booking in bookings
        ]
    }), 200

# =====================================================
# REJECT BOOKING API
# =====================================================

@app.put("/api/driver/bookings/<int:booking_id>/reject")
@jwt_required()
@approved_driver_required
def reject_booking(booking_id):

    driver = get_current_driver()

    if not driver:
        return jsonify({
            "message": "Driver not found."
        }), 404

    try:
        booking = db.session.execute(
            db.select(Booking)
            .filter_by(id=booking_id)
            .with_for_update()
        ).scalar_one_or_none()

        if not booking:
            return jsonify({
                "message": "Booking not found."
            }), 404

        if booking.status != "pending" or booking.driver_id is not None:
            return jsonify({
                "message": "Booking is no longer available."
            }), 409

        existing = BookingRejection.query.filter_by(
            booking_id=booking_id,
            driver_id=driver.id
        ).first()

        if existing:
            return jsonify({
                "message": "Booking already rejected."
            }), 409

        rejection = BookingRejection(
            booking_id=booking_id,
            driver_id=driver.id
        )

        db.session.add(rejection)
        db.session.commit()

        return jsonify({
            "message": "Booking rejected successfully.",
            "booking_id": booking_id,
            "driver_id": driver.id,
            "booking_status": booking.status
        }), 200

    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Booking rejection failed")

        return jsonify({
            "message": "Database error while rejecting booking."
        }), 500

# =====================================================
# ACCEPT BOOKING API
# =====================================================

@app.put("/api/driver/bookings/<int:booking_id>/accept")
@jwt_required()
@approved_driver_required
def accept_booking(booking_id):

    driver = get_current_driver()

    if not driver:
        return jsonify({
            "message": "Driver not found."
        }), 404

    try:
        booking = db.session.execute(
            db.select(Booking)
            .filter_by(id=booking_id)
            .with_for_update()
        ).scalar_one_or_none()

        if not booking:
            return jsonify({
                "message": "Booking not found."
            }), 404

        if booking.status != "pending" or booking.driver_id is not None:
            return jsonify({
                "message": "Booking is no longer available."
            }), 409

        application = DriverApplication.query.filter_by(
            driver_id=driver.id,
            status="APPROVED"
        ).first()
        vehicle_capacities = {
            "bike": {"bike": 1},
            "auto rickshaw": {"auto": 4},
            "auto": {"auto": 4},
            "car": {"sedan": 4},
            "sedan": {"sedan": 4},
            "economy": {"economy": 6},
            "premium": {"premium": 6},
        }
        capacities = vehicle_capacities.get(
            (application.vehicle_category if application else "").strip().lower(),
            {}
        )
        snapshot = booking.fare_snapshot
        if (
            not snapshot
            or booking.vehicle_type not in capacities
            or snapshot.passenger_count > capacities[booking.vehicle_type]
        ):
            return jsonify({
                "message": "This request does not match your approved vehicle capacity."
            }), 409

        booking.driver_id = driver.id
        booking.status = "accepted"

        db.session.commit()
        socketio.emit("booking_status", {
            "booking_id": booking.id,
            "status": booking.status
        }, to=tracking_room(booking.id))

        return jsonify({
            "message": "Booking accepted successfully.",
            "booking": {
                "id": booking.id,
                "driver_id": booking.driver_id,
                "passenger_name": booking.passenger_name,
                "pickup_location": booking.pickup_location,
                "drop_location": booking.drop_location,
                "status": booking.status
            }
        }), 200

    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Booking acceptance failed")

        return jsonify({
            "message": "Database error while accepting booking."
        }), 500

# =====================================================
# MY BOOKINGS API
# =====================================================

@app.get("/api/driver/my-bookings")
@jwt_required()
@approved_driver_required
def my_bookings():

    driver = get_current_driver()

    if not driver:
        return jsonify({
            "message": "Driver not found."
        }), 404

    try:
        bookings = Booking.query.filter_by(
            driver_id=driver.id
        ).order_by(
            Booking.created_at.desc()
        ).all()

        booking_list = []

        for booking in bookings:
            booking_list.append({
                "id": booking.id,
                "passenger_name": booking.passenger_name,
                "passenger_phone": booking.passenger_phone,
                "pickup_location": booking.pickup_location,
                "drop_location": booking.drop_location,
                "pickup_datetime": booking.pickup_datetime.isoformat(),
                "vehicle_type": booking.vehicle_type,
                "estimated_fare": float(booking.estimated_fare)
                    if booking.estimated_fare is not None else None,
                "status": booking.status,
                "created_at": booking.created_at.isoformat()
                    if booking.created_at else None
            })

        return jsonify({
            "message": "Driver bookings retrieved successfully.",
            "driver_id": driver.id,
            "total_bookings": len(booking_list),
            "bookings": booking_list
        }), 200

    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("My bookings retrieval failed")

        return jsonify({
            "message": "Database error while retrieving bookings."
        }), 500

    # =====================================================
# PASSENGER MY BOOKINGS API
# =====================================================

@app.get("/api/passenger/my-bookings")
@jwt_required()
def passenger_my_bookings():

    passenger_id = get_jwt_identity()

    passenger = db.session.get(
        Passenger,
        int(passenger_id)
    )

    if not passenger:
        return jsonify({
            "message": "Passenger not found."
        }), 404

    try:
        bookings = Booking.query.filter_by(
            passenger_id=passenger.id
        ).order_by(
            Booking.created_at.desc()
        ).all()

        booking_list = []

        for booking in bookings:
            booking_list.append({
                "id": booking.id,
                "passenger_name": booking.passenger_name,
                "passenger_phone": booking.passenger_phone,
                "pickup_location": booking.pickup_location,
                "drop_location": booking.drop_location,
                "pickup_datetime": booking.pickup_datetime.isoformat(),
                "vehicle_type": booking.vehicle_type,
                "estimated_fare": (
                    float(booking.estimated_fare)
                    if booking.estimated_fare is not None else None
                ),
                "status": booking.status,
                "driver_id": booking.driver_id,
                "created_at": (
                    booking.created_at.isoformat()
                    if booking.created_at else None
                )
            })

        return jsonify({
            "message": "Passenger bookings retrieved successfully.",
            "passenger_id": passenger.id,
            "total_bookings": len(booking_list),
            "bookings": booking_list
        }), 200

    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception(
            "Passenger bookings retrieval failed"
        )

        return jsonify({
            "message": "Database error while retrieving bookings."
        }), 500
# =====================================================
# PASSENGER BOOKING DETAILS API
# =====================================================

@app.get("/api/passenger/bookings/<int:booking_id>")
@jwt_required()
def passenger_booking_details(booking_id):

    passenger_id = get_jwt_identity()

    passenger = db.session.get(Passenger, int(passenger_id))

    if not passenger:
        return jsonify({
            "message": "Passenger not found."
        }), 404

    try:
        booking = Booking.query.filter_by(
            id=booking_id,
            passenger_id=passenger.id
        ).first()

        if not booking:
            return jsonify({
                "message": "Booking not found."
            }), 404

        return jsonify({
            "message": "Booking details retrieved successfully.",
            "booking": {
                "id": booking.id,
                "passenger_id": booking.passenger_id,
                "passenger_name": booking.passenger_name,
                "passenger_phone": booking.passenger_phone,
                "pickup_location": booking.pickup_location,
                "drop_location": booking.drop_location,
                "pickup_datetime": booking.pickup_datetime.isoformat()
                    if booking.pickup_datetime else None,
                "vehicle_type": booking.vehicle_type,
                "estimated_fare": (
                    float(booking.estimated_fare)
                    if booking.estimated_fare is not None else None
                ),
                "status": booking.status,
                "driver_id": booking.driver_id,
                "created_at": (
                    booking.created_at.isoformat()
                    if booking.created_at else None
                )
            }
        }), 200

    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Booking details retrieval failed")

        return jsonify({
            "message": "Database error while retrieving booking details."
        }), 500


@app.put("/api/passenger/bookings/<int:booking_id>/cancel")
@jwt_required()
def passenger_cancel_booking(booking_id):

    passenger_id = get_jwt_identity()

    passenger = db.session.get(Passenger, int(passenger_id))

    if not passenger:
        return jsonify({
            "message": "Passenger not found."
        }), 404

    try:
        booking = Booking.query.filter_by(
            id=booking_id,
            passenger_id=passenger.id
        ).first()

        if not booking:
            return jsonify({
                "message": "Booking not found."
            }), 404

        if booking.status != "pending":
            return jsonify({
                "message": "Only pending bookings can be cancelled.",
                "current_status": booking.status
            }), 400

        booking.status = "cancelled"
        db.session.commit()
        socketio.emit("booking_status", {
            "booking_id": booking.id,
            "status": booking.status
        }, to=tracking_room(booking.id))

        return jsonify({
            "message": "Booking cancelled successfully.",
            "booking": {
                "id": booking.id,
                "status": booking.status,
                "pickup_location": booking.pickup_location,
                "drop_location": booking.drop_location
            }
        }), 200

    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Passenger booking cancellation failed")

        return jsonify({
            "message": "Database error while cancelling booking."
        }), 500


@app.get("/api/passenger/booking-history")
@jwt_required()
def passenger_booking_history():

    passenger_id = get_jwt_identity()

    passenger = db.session.get(Passenger, int(passenger_id))

    if not passenger:
        return jsonify({
            "message": "Passenger not found."
        }), 404

    try:
        bookings = Booking.query.filter_by(
            passenger_id=passenger.id
        ).order_by(
            Booking.created_at.desc()
        ).all()

        statistics = {
            "total_bookings": len(bookings),
            "pending": 0,
            "accepted": 0,
            "ongoing": 0,
            "completed": 0,
            "cancelled": 0
        }

        booking_list = []

        for booking in bookings:
            if booking.status in statistics:
                statistics[booking.status] += 1

            booking_list.append({
                "id": booking.id,
                "pickup_location": booking.pickup_location,
                "drop_location": booking.drop_location,
                "pickup_datetime": booking.pickup_datetime.isoformat()
                    if booking.pickup_datetime else None,
                "vehicle_type": booking.vehicle_type,
                "estimated_fare": (
                    float(booking.estimated_fare)
                    if booking.estimated_fare is not None else None
                ),
                "status": booking.status,
                "driver_id": booking.driver_id,
                "created_at": booking.created_at.isoformat()
                    if booking.created_at else None
            })

        return jsonify({
            "message": "Passenger booking history retrieved successfully.",
            "statistics": statistics,
            "bookings": booking_list
        }), 200

    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Passenger booking history retrieval failed")

        return jsonify({
            "message": "Database error while retrieving booking history."
        }), 500


def passenger_settings_payload(passenger):
    preferences = PassengerPreference.query.filter_by(
        passenger_id=passenger.id
    ).first()
    places = PassengerSavedPlace.query.filter_by(
        passenger_id=passenger.id
    ).order_by(PassengerSavedPlace.created_at.asc()).all()
    return {
        "preferences": {
            "appearance": preferences.appearance if preferences else "light",
            "communication_method": (
                preferences.communication_method if preferences else "call"
            ),
            "nearby_driver_alert": (
                preferences.nearby_driver_alert if preferences else False
            )
        },
        "places": [{
            "id": place.id,
            "type": place.place_type,
            "label": place.label,
            "place_id": place.place_id,
            "address": place.address
        } for place in places]
    }


@app.get("/api/passenger/settings")
@jwt_required()
def get_passenger_settings():
    passenger = get_current_passenger()
    if not passenger:
        return jsonify({"message": "An active customer account is required."}), 403
    return jsonify(passenger_settings_payload(passenger)), 200


@app.put("/api/passenger/settings")
@jwt_required()
def update_passenger_settings():
    passenger = get_current_passenger()
    if not passenger:
        return jsonify({"message": "An active customer account is required."}), 403
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"message": "Valid customer settings are required."}), 400
    appearance = data.get("appearance")
    communication_method = data.get("communication_method")
    nearby_alert = data.get("nearby_driver_alert")
    if appearance not in {"light", "dark"}:
        return jsonify({"message": "Choose light or dark appearance."}), 400
    if communication_method not in {"call", "sms"}:
        return jsonify({"message": "Choose call or SMS for driver communication."}), 400
    if not isinstance(nearby_alert, bool):
        return jsonify({"message": "Nearby-driver alerts must be enabled or disabled."}), 400
    preferences = PassengerPreference.query.filter_by(
        passenger_id=passenger.id
    ).first()
    if not preferences:
        preferences = PassengerPreference(passenger_id=passenger.id)
        db.session.add(preferences)
    preferences.appearance = appearance
    preferences.communication_method = communication_method
    preferences.nearby_driver_alert = nearby_alert
    try:
        db.session.commit()
        return jsonify(passenger_settings_payload(passenger)), 200
    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Passenger settings update failed.")
        return jsonify({"message": "Database error while saving settings."}), 500


@app.post("/api/passenger/settings/places")
@jwt_required()
def save_passenger_place():
    passenger = get_current_passenger()
    if not passenger:
        return jsonify({"message": "An active customer account is required."}), 403
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"message": "Valid place details are required."}), 400
    place_type = str(data.get("type", "")).strip().upper()
    label = str(data.get("label", "")).strip()
    place_id = data.get("place_id")
    if place_type not in {"HOME", "WORK", "SAVED"}:
        return jsonify({"message": "Choose Home, Work or Saved place."}), 400
    if not label or len(label) > 60:
        return jsonify({"message": "Enter a place label of up to 60 characters."}), 400
    try:
        address = resolve_place(
            place_id,
            os.getenv("GOOGLE_MAPS_SERVER_API_KEY")
        )
        existing = PassengerSavedPlace.query.filter_by(
            passenger_id=passenger.id,
            place_type=place_type,
            place_id=place_id
        ).first()
        if place_type in {"HOME", "WORK"}:
            existing = PassengerSavedPlace.query.filter_by(
                passenger_id=passenger.id,
                place_type=place_type
            ).first()
        elif not existing and PassengerSavedPlace.query.filter_by(
            passenger_id=passenger.id,
            place_type="SAVED"
        ).count() >= 20:
            return jsonify({"message": "You can save up to 20 places."}), 400
        if not existing:
            existing = PassengerSavedPlace(
                passenger_id=passenger.id,
                place_type=place_type
            )
            db.session.add(existing)
        existing.label = label
        existing.place_id = place_id
        existing.address = address
        db.session.commit()
        return jsonify(passenger_settings_payload(passenger)), 200
    except LocationServiceError as error:
        return jsonify({"message": str(error)}), error.status_code
    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Passenger saved-place update failed.")
        return jsonify({"message": "Database error while saving the place."}), 500


@app.delete("/api/passenger/settings/places/<int:place_id>")
@jwt_required()
def delete_passenger_place(place_id):
    passenger = get_current_passenger()
    if not passenger:
        return jsonify({"message": "An active customer account is required."}), 403
    place = PassengerSavedPlace.query.filter_by(
        id=place_id,
        passenger_id=passenger.id
    ).first()
    if not place:
        return jsonify({"message": "Saved place not found."}), 404
    try:
        db.session.delete(place)
        db.session.commit()
        return jsonify(passenger_settings_payload(passenger)), 200
    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Passenger saved-place removal failed.")
        return jsonify({"message": "Database error while removing the place."}), 500


@app.get("/api/passenger/dashboard")
@jwt_required()
def passenger_dashboard():

    passenger_id = get_jwt_identity()

    passenger = db.session.get(Passenger, int(passenger_id))

    if not passenger:
        return jsonify({
            "message": "Passenger not found."
        }), 404

    try:
        bookings = Booking.query.filter_by(
            passenger_id=passenger.id
        ).order_by(
            Booking.created_at.desc()
        ).all()

        statistics = {
            "total_bookings": len(bookings),
            "pending": 0,
            "accepted": 0,
            "ongoing": 0,
            "completed": 0,
            "cancelled": 0
        }

        for booking in bookings:
            if booking.status in statistics:
                statistics[booking.status] += 1

        recent_bookings = []

        for booking in bookings[:5]:
            recent_bookings.append({
                "id": booking.id,
                "pickup_location": booking.pickup_location,
                "drop_location": booking.drop_location,
                "pickup_datetime": booking.pickup_datetime.isoformat()
                    if booking.pickup_datetime else None,
                "vehicle_type": booking.vehicle_type,
                "estimated_fare": (
                    float(booking.estimated_fare)
                    if booking.estimated_fare is not None else None
                ),
                "status": booking.status,
                "driver_id": booking.driver_id,
                "created_at": booking.created_at.isoformat()
                    if booking.created_at else None
            })

        return jsonify({
            "message": "Passenger dashboard retrieved successfully.",
            "passenger": {
                "id": passenger.id,
                "name": passenger.name,
                "email": passenger.email,
                "phone": passenger.phone,
                "created_at": passenger.created_at.isoformat()
                    if passenger.created_at else None
            },
            "statistics": statistics,
            "recent_bookings": recent_bookings
        }), 200

    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Passenger dashboard retrieval failed")

        return jsonify({
            "message": "Database error while retrieving passenger dashboard."
        }), 500


@app.get("/api/passenger/bookings/<int:booking_id>/track")
@jwt_required()
def passenger_track_booking(booking_id):

    passenger = get_current_passenger()

    if not passenger:
        return jsonify({
            "message": "An active customer account is required."
        }), 403

    try:
        booking = Booking.query.filter_by(
            id=booking_id,
            passenger_id=passenger.id
        ).first()

        if not booking:
            return jsonify({
                "message": "Booking not found."
            }), 404

        driver_details = None
        vehicle_details = None

        if booking.driver_id is not None:
            driver = db.session.get(Driver, booking.driver_id)

            if driver:
                driver_details = {
                    "id": driver.id,
                    "name": driver.name,
                    "phone": driver.phone,
                    "email": driver.email
                }

                vehicle = Vehicle.query.filter_by(
                    driver_id=driver.id
                ).first()

                if vehicle:
                    vehicle_details = {
                        "vehicle_type": vehicle.vehicle_type,
                        "number_plate": vehicle.number_plate
                    }

        return jsonify({
            "message": "Booking tracking details retrieved successfully.",
            "booking": {
                "id": booking.id,
                "pickup_location": booking.pickup_location,
                "drop_location": booking.drop_location,
                "pickup_datetime": booking.pickup_datetime.isoformat()
                    if booking.pickup_datetime else None,
                "status": booking.status,
                "estimated_fare": (
                    float(booking.estimated_fare)
                    if booking.estimated_fare is not None else None
                ),
                "driver_location": ({
                    "latitude": booking.driver_latitude,
                    "longitude": booking.driver_longitude,
                    "updated_at": (
                        booking.location_updated_at.isoformat() + "Z"
                        if booking.location_updated_at else None
                    )
                } if booking.driver_latitude is not None
                    and booking.driver_longitude is not None else None)
            },
            "driver": driver_details,
            "vehicle": vehicle_details
        }), 200

    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Passenger booking tracking failed")

        return jsonify({
            "message": "Database error while retrieving tracking details."
        }), 500


@app.get("/api/passenger/bookings/<int:booking_id>/route")
@jwt_required()
def passenger_live_route(booking_id):
    passenger = get_current_passenger()
    if not passenger:
        return jsonify({"message": "An active customer account is required."}), 403

    booking = Booking.query.filter_by(
        id=booking_id,
        passenger_id=passenger.id
    ).first()
    if not booking or booking.status not in {"accepted", "ongoing"}:
        return jsonify({"message": "This booking is not available for live routing."}), 404
    try:
        route = booking_live_route(booking)
        return jsonify({
            "booking_id": booking.id,
            "status": booking.status,
            **route
        }), 200
    except LocationServiceError as error:
        return jsonify({"message": str(error)}), error.status_code
    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Passenger live route lookup failed")
        return jsonify({"message": "Database error while retrieving the live route."}), 500


def booking_live_route(booking):
    if booking.driver_latitude is None or booking.driver_longitude is None:
        raise LocationServiceError(
            "Waiting for the driver's first location update.",
            status_code=409
        )
    location_age = (
        utc_now_naive() - booking.location_updated_at
        if booking.location_updated_at else None
    )
    if location_age is None or location_age > timedelta(seconds=90):
        raise LocationServiceError(
            "Waiting for a fresh driver location update.",
            status_code=409
        )
    if not booking.fare_snapshot:
        raise LocationServiceError(
            "Route details are unavailable for this booking.",
            status_code=409
        )
    destination_place_id = (
        booking.fare_snapshot.origin_place_id
        if booking.status == "accepted"
        else booking.fare_snapshot.destination_place_id
    )
    return get_live_route(
        booking.driver_latitude,
        booking.driver_longitude,
        destination_place_id,
        os.getenv("GOOGLE_MAPS_SERVER_API_KEY")
    )


@app.get("/api/driver/bookings/<int:booking_id>/route")
@jwt_required()
@approved_driver_required
def driver_live_route(booking_id):
    driver = get_current_driver()
    if not driver:
        return jsonify({"message": "Driver not found."}), 404
    booking = Booking.query.filter(
        Booking.id == booking_id,
        Booking.driver_id == driver.id,
        Booking.status.in_(("accepted", "ongoing"))
    ).first()
    if not booking:
        return jsonify({"message": "Active booking not found."}), 404

    try:
        route = booking_live_route(booking)
        return jsonify({
            "booking_id": booking.id,
            "status": booking.status,
            **route
        }), 200
    except LocationServiceError as error:
        return jsonify({"message": str(error)}), error.status_code
    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Driver live route lookup failed")
        return jsonify({"message": "Database error while retrieving the live route."}), 500


    # =====================================================
# BOOKING STATUS UPDATE API
# =====================================================

@app.put("/api/driver/bookings/<int:booking_id>/status")
@jwt_required()
@approved_driver_required
def update_booking_status(booking_id):

    driver = get_current_driver()

    if not driver:
        return jsonify({
            "message": "Driver not found."
        }), 404

    data = request.get_json()

    if not data or "status" not in data:
        return jsonify({
            "message": "Booking status is required."
        }), 400

    new_status = data["status"].strip().lower()

    if new_status not in ["ongoing", "completed"]:
        return jsonify({
            "message": "Invalid status. Use ongoing or completed."
        }), 400

    try:
        booking = db.session.execute(
            db.select(Booking)
            .filter_by(
                id=booking_id,
                driver_id=driver.id
            )
            .with_for_update()
        ).scalar_one_or_none()

        if not booking:
            return jsonify({
                "message": "Booking not found."
            }), 404

        # Validate status transition
        if booking.status == "accepted" and new_status == "ongoing":
            booking.status = "ongoing"

        elif booking.status == "ongoing" and new_status == "completed":
            booking.status = "completed"

        else:
            return jsonify({
                "message": "Invalid booking status transition.",
                "current_status": booking.status,
                "requested_status": new_status
            }), 409

        db.session.commit()
        socketio.emit("booking_status", {
            "booking_id": booking.id,
            "status": booking.status
        }, to=tracking_room(booking.id))

        return jsonify({
            "message": "Booking status updated successfully.",
            "booking_id": booking.id,
            "driver_id": driver.id,
            "booking_status": booking.status
        }), 200

    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Booking status update failed")

        return jsonify({
            "message": "Database error while updating booking status."
        }), 500

@app.route("/api/driver/update-location", methods=["PUT"])
@jwt_required()
@approved_driver_required
def update_driver_location():

    driver_id = get_jwt_identity()

    data = request.get_json()

    latitude = data.get("latitude")
    longitude = data.get("longitude")

    if latitude is None or longitude is None:
        return jsonify({
            "message": "Latitude and longitude are required."
        }), 400

    try:
        latitude = float(latitude)
        longitude = float(longitude)
    except (ValueError, TypeError):
        return jsonify({
            "message": "Invalid location coordinates."
        }), 400

    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        return jsonify({
            "message": "Invalid latitude or longitude."
        }), 400

    booking = Booking.query.filter_by(
        driver_id=int(driver_id),
        status="ongoing"
    ).first()

    if not booking:
        return jsonify({
            "message": "No ongoing booking found."
        }), 404

    booking.driver_latitude = latitude
    booking.driver_longitude = longitude
    booking.location_updated_at = db.func.now()

    db.session.commit()

    return jsonify({
        "message": "Driver location updated successfully.",
        "booking_id": booking.id,
        "latitude": latitude,
        "longitude": longitude
    }), 200


@app.post("/api/driver/bookings/<int:booking_id>/location")
@jwt_required()
@approved_driver_required
def update_booking_location(booking_id):
    driver = get_current_driver()
    if not driver:
        return jsonify({"message": "Driver not found."}), 404

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"message": "Valid location coordinates are required."}), 400
    latitude = data.get("latitude")
    longitude = data.get("longitude")
    if (
        isinstance(latitude, bool)
        or not isinstance(latitude, (int, float))
        or isinstance(longitude, bool)
        or not isinstance(longitude, (int, float))
    ):
        return jsonify({"message": "Valid location coordinates are required."}), 400

    latitude = float(latitude)
    longitude = float(longitude)
    if (
        not math.isfinite(latitude)
        or not math.isfinite(longitude)
        or not -90 <= latitude <= 90
        or not -180 <= longitude <= 180
    ):
        return jsonify({"message": "Invalid latitude or longitude."}), 400

    try:
        booking = Booking.query.filter(
            Booking.id == booking_id,
            Booking.driver_id == driver.id,
            Booking.status.in_(("accepted", "ongoing"))
        ).first()
        if not booking:
            return jsonify({"message": "Active booking not found."}), 404

        updated_at = utc_now_naive()
        active_bookings = Booking.query.filter(
            Booking.driver_id == driver.id,
            Booking.status.in_(("accepted", "ongoing"))
        ).all()
        for active_booking in active_bookings:
            active_booking.driver_latitude = latitude
            active_booking.driver_longitude = longitude
            active_booking.location_updated_at = updated_at
        db.session.commit()

        for active_booking in active_bookings:
            socketio.emit("driver_location", {
                "booking_id": active_booking.id,
                "latitude": latitude,
                "longitude": longitude,
                "updated_at": updated_at.isoformat() + "Z"
            }, to=tracking_room(active_booking.id))
        return jsonify({
            "message": "Driver location updated successfully.",
            "booking_id": booking.id,
            "latitude": latitude,
            "longitude": longitude,
            "updated_at": updated_at.isoformat() + "Z",
            "shared_booking_count": len(active_bookings)
        }), 200
    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Booking location update failed")
        return jsonify({"message": "Database error while updating driver location."}), 500


# =====================================================
# DRIVER VERIFICATION APPLICATION
# =====================================================

@app.get("/api/driver/application")
@jwt_required()
def get_driver_application():
    if get_jwt().get("role") != "driver":
        return jsonify({"message": "A driver account is required."}), 403

    driver = get_current_driver()
    if not driver or driver.is_deleted or not driver.is_active:
        return jsonify({"message": "Driver account is inactive."}), 403

    application = DriverApplication.query.filter_by(
        driver_id=driver.id
    ).first()
    return jsonify({
        "application": (
            application_json(application) if application else None
        ),
        "status": application.status if application else "NOT_SUBMITTED"
    }), 200


@app.post("/api/driver/application")
@jwt_required()
def submit_driver_application():
    if get_jwt().get("role") != "driver":
        return jsonify({"message": "A driver account is required."}), 403

    driver = get_current_driver()
    if not driver or driver.is_deleted or not driver.is_active:
        return jsonify({"message": "Driver account is inactive."}), 403

    cipher = document_cipher()
    if not cipher:
        return jsonify({
            "message": (
                "Document encryption is not configured. Set a valid "
                "LHB_DOCUMENT_ENCRYPTION_KEY before submitting applications."
            )
        }), 503

    full_name = request.form.get("full_name", "").strip()
    category = request.form.get("vehicle_category", "").strip().title()
    registration = request.form.get(
        "vehicle_registration_number", ""
    ).strip().upper()
    license_number = request.form.get(
        "license_number", ""
    ).strip().upper()
    license_number = re.sub(r"\s+", "", license_number)
    identity_type = request.form.get(
        "identity_proof_type", ""
    ).strip().upper()
    consent = request.form.get("identity_consent", "").strip().lower()

    if not full_name or len(full_name) > 100:
        return jsonify({"message": "Enter a valid full name."}), 400
    if category not in {
        "Bike", "Auto Rickshaw", "Car", "Sedan", "Economy", "Premium"
    }:
        return jsonify({"message": "Select a valid vehicle category."}), 400
    if not re.fullmatch(r"[A-Z0-9 -]{5,25}", registration):
        return jsonify({
            "message": "Enter a valid vehicle registration number."
        }), 400
    if not re.fullmatch(r"[A-Z0-9/-]{5,25}", license_number):
        return jsonify({"message": "Enter a valid driving licence number."}), 400
    if identity_type not in {"AADHAAR", "PAN"}:
        return jsonify({"message": "Select Aadhaar or PAN as identity proof."}), 400
    if consent != "true":
        return jsonify({
            "message": "Consent is required before submitting identity documents."
        }), 400

    db.session.query(Driver).filter_by(
        id=driver.id
    ).with_for_update().first()
    application = DriverApplication.query.filter_by(
        driver_id=driver.id
    ).with_for_update().first()
    if application and application.status not in {
        "NOT_SUBMITTED", "REJECTED", "RESUBMISSION_REQUIRED"
    }:
        return jsonify({
            "message": "An application is already submitted or approved.",
            "status": application.status
        }), 409

    required_uploads = {
        "profile_photo": (True, "profile_photo_file"),
        "license_front": (False, "license_front_file"),
        "license_back": (False, "license_back_file"),
        "identity_document": (False, "identity_document_file")
    }
    new_files = {}
    old_files = []
    try:
        for field, (image_only, model_field) in required_uploads.items():
            upload = request.files.get(field)
            new_files[model_field] = save_private_document(
                upload,
                image_only=image_only
            )

        encrypted_license = cipher.encrypt(
            license_number.encode("utf-8")
        ).decode("ascii")

        if application:
            old_files = [
                getattr(application, field)
                for _, field in required_uploads.values()
            ]
            for model_field, filename in new_files.items():
                setattr(application, model_field, filename)
        else:
            application = DriverApplication(
                driver_id=driver.id,
                **new_files
            )
            db.session.add(application)

        application.full_name = full_name
        application.vehicle_category = category
        application.vehicle_registration_number = registration
        application.encrypted_license_number = encrypted_license
        application.identity_proof_type = identity_type
        application.consent_at = utc_now_naive()
        application.status = "PENDING"
        application.rejection_reason = None
        application.submitted_at = utc_now_naive()
        application.reviewed_at = None
        application.approved_by_admin_id = None
        application.is_online = False
        driver.name = full_name
        vehicle = driver.vehicle or Vehicle()
        vehicle.vehicle_type = category
        vehicle.number_plate = registration
        if not driver.vehicle:
            vehicle.driver_id = driver.id
            db.session.add(vehicle)

        db.session.commit()
        for filename in old_files:
            if filename and filename not in new_files.values():
                (Path(app.config["DRIVER_DOCUMENT_FOLDER"]) / filename).unlink(
                    missing_ok=True
                )
    except ValueError as error:
        db.session.rollback()
        for filename in new_files.values():
            (Path(app.config["DRIVER_DOCUMENT_FOLDER"]) / filename).unlink(
                missing_ok=True
            )
        return jsonify({"message": str(error)}), 400
    except IntegrityError:
        db.session.rollback()
        for filename in new_files.values():
            (Path(app.config["DRIVER_DOCUMENT_FOLDER"]) / filename).unlink(
                missing_ok=True
            )
        return jsonify({
            "message": "An application has already been submitted."
        }), 409
    except SQLAlchemyError:
        db.session.rollback()
        for filename in new_files.values():
            (Path(app.config["DRIVER_DOCUMENT_FOLDER"]) / filename).unlink(
                missing_ok=True
            )
        app.logger.exception("Driver application submission failed.")
        return jsonify({
            "message": "Database error while submitting the application."
        }), 500

    return jsonify({
        "message": (
            "Your documents are under verification. "
            "Please wait for Admin approval."
        ),
        "application": application_json(application)
    }), 201


@app.get("/api/driver/application/documents/<document_type>")
@jwt_required()
def get_driver_application_document(document_type):
    document_fields = {
        "profile_photo": "profile_photo_file",
        "license_front": "license_front_file",
        "license_back": "license_back_file",
        "identity_document": "identity_document_file"
    }
    if document_type not in document_fields:
        return jsonify({"message": "Document not found."}), 404

    driver_id = None
    if get_jwt().get("role") == "driver":
        driver = get_current_driver()
        if driver and driver.is_active and not driver.is_deleted:
            driver_id = driver.id
    elif current_admin():
        try:
            driver_id = int(request.args.get("driver_id", ""))
        except ValueError:
            return jsonify({"message": "Driver ID is required."}), 400
    else:
        return jsonify({"message": "Unauthorized document request."}), 403

    application = DriverApplication.query.filter_by(
        driver_id=driver_id
    ).first()
    if not application:
        return jsonify({"message": "Document not found."}), 404

    filename = getattr(application, document_fields[document_type])
    cipher = document_cipher()
    if not cipher:
        return jsonify({"message": "Document encryption is not configured."}), 503
    try:
        encrypted = (
            Path(app.config["DRIVER_DOCUMENT_FOLDER"]) / filename
        ).read_bytes()
        contents = cipher.decrypt(encrypted)
    except FileNotFoundError:
        app.logger.exception("A submitted driver document is missing.")
        return jsonify({"message": "Document is unavailable."}), 404
    except InvalidToken:
        app.logger.exception("Unable to decrypt a submitted driver document.")
        return jsonify({"message": "Document is unavailable."}), 500

    return send_file(
        io.BytesIO(contents),
        mimetype=mimetypes.guess_type(filename)[0] or "application/octet-stream",
        download_name=filename,
        as_attachment=False
    )


@app.get("/api/admin/driver-applications")
@jwt_required()
def admin_driver_applications():
    admin = current_admin()
    if not admin:
        return jsonify({"message": "Unauthorized admin request."}), 403

    status = request.args.get("status", "").strip().upper()
    allowed_statuses = {
        "NOT_SUBMITTED", "PENDING", "UNDER_REVIEW", "APPROVED",
        "REJECTED", "RESUBMISSION_REQUIRED"
    }
    if status and status not in allowed_statuses:
        return jsonify({"message": "Invalid application status filter."}), 400

    query = Driver.query.filter_by(is_deleted=False).outerjoin(
        DriverApplication,
        DriverApplication.driver_id == Driver.id
    )
    if status == "NOT_SUBMITTED":
        query = query.filter(DriverApplication.id.is_(None))
    elif status:
        query = query.filter(DriverApplication.status == status)
    drivers = query.order_by(Driver.created_at.desc()).all()
    applications = [
        DriverApplication.query.filter_by(driver_id=driver.id).first()
        for driver in drivers
    ]
    return jsonify({
        "total": len(drivers),
        "applications": [
            application_json(application, admin_access=True)
            if application else {
                "driver_id": driver.id,
                "full_name": driver.name,
                "phone": driver.phone,
                "email": driver.email,
                "status": "NOT_SUBMITTED",
                "documents": {}
            }
            for driver, application in zip(drivers, applications)
        ]
    }), 200


@app.get("/api/admin/driver-applications/<int:driver_id>")
@jwt_required()
def admin_get_driver_application(driver_id):
    if not current_admin():
        return jsonify({"message": "Unauthorized admin request."}), 403

    driver = db.session.get(Driver, driver_id)
    if not driver or driver.is_deleted:
        return jsonify({"message": "Driver not found."}), 404

    application = DriverApplication.query.filter_by(
        driver_id=driver_id
    ).first()
    reviews = []
    if application:
        reviews = DriverApplicationReview.query.filter_by(
            application_id=application.id
        ).order_by(DriverApplicationReview.created_at.desc()).all()
    return jsonify({
        "application": application_json(application, admin_access=True)
        if application else {
            "driver_id": driver.id,
            "full_name": driver.name,
            "phone": driver.phone,
            "email": driver.email,
            "status": "NOT_SUBMITTED",
            "documents": {}
        },
        "review_history": [
            {
                "action": review.action,
                "reason": review.reason,
                "admin_id": review.admin_id,
                "created_at": review.created_at.isoformat()
                if review.created_at else None
            }
            for review in reviews
        ]
    }), 200


@app.put("/api/admin/driver-applications/<int:driver_id>/review")
@jwt_required()
def admin_review_driver_application(driver_id):
    admin = current_admin()
    if not admin:
        return jsonify({"message": "Unauthorized admin request."}), 403

    data = request.get_json(silent=True) or {}
    action = str(data.get("status", "")).strip().upper()
    reason = str(data.get("reason", "")).strip()
    allowed_actions = {
        "UNDER_REVIEW", "APPROVED", "REJECTED", "RESUBMISSION_REQUIRED"
    }
    if action not in allowed_actions:
        return jsonify({"message": "Select a valid review action."}), 400
    if action in {"REJECTED", "RESUBMISSION_REQUIRED"} and not reason:
        return jsonify({
            "message": "A rejection or resubmission reason is required."
        }), 400
    if len(reason) > 2000:
        return jsonify({"message": "Review reason is too long."}), 400

    application = DriverApplication.query.filter_by(
        driver_id=driver_id
    ).with_for_update().first()
    if not application:
        return jsonify({"message": "Driver application not found."}), 404
    if application.status not in {"PENDING", "UNDER_REVIEW"}:
        return jsonify({
            "message": "Only pending applications can be reviewed.",
            "status": application.status
        }), 409

    application.status = action
    application.rejection_reason = (
        reason if action in {"REJECTED", "RESUBMISSION_REQUIRED"} else None
    )
    application.reviewed_at = utc_now_naive()
    application.approved_by_admin_id = (
        admin.id if action == "APPROVED" else None
    )
    if action != "APPROVED":
        application.is_online = False
    db.session.add(DriverApplicationReview(
        application_id=application.id,
        admin_id=admin.id,
        action=action,
        reason=reason or None
    ))
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Driver application review failed.")
        return jsonify({
            "message": "Database error while saving the review."
        }), 500

    return jsonify({
        "message": f"Driver application marked {action}.",
        "application": application_json(application)
    }), 200


@app.put("/api/driver/availability")
@jwt_required()
@approved_driver_required
def set_driver_availability():
    driver = get_current_driver()
    if not driver:
        return jsonify({"message": "Driver not found."}), 404

    application = DriverApplication.query.filter_by(
        driver_id=driver.id
    ).first()
    if not application or application.status != "APPROVED":
        return jsonify({
            "message": "Driver verification approval is required."
        }), 403

    data = request.get_json(silent=True) or {}
    if not isinstance(data.get("is_online"), bool):
        return jsonify({"message": "is_online must be true or false."}), 400

    application.is_online = data["is_online"]
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Driver availability update failed.")
        return jsonify({
            "message": "Database error while updating availability."
        }), 500
    return jsonify({"is_online": application.is_online}), 200


WALLET_CURRENCY = "INR"
MAX_WALLET_AMOUNT = Decimal("9999999999.99")


def parse_wallet_amount(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None
    if (
        not amount.is_finite()
        or amount <= 0
        or amount > MAX_WALLET_AMOUNT
        or amount != amount.quantize(Decimal("0.01"))
    ):
        return None
    return amount


def wallet_amount_json(amount):
    return format(Decimal(str(amount or 0)).quantize(Decimal("0.01")), "f")


def driver_wallet_totals(driver_id):
    credits = db.session.query(
        db.func.coalesce(db.func.sum(DriverWalletTransaction.amount), 0)
    ).filter_by(
        driver_id=driver_id,
        entry_type="EARNING"
    ).scalar()
    payouts = db.session.query(
        db.func.coalesce(db.func.sum(DriverWalletTransaction.amount), 0)
    ).filter_by(
        driver_id=driver_id,
        entry_type="PAYOUT"
    ).scalar()
    pending = db.session.query(
        db.func.coalesce(db.func.sum(DriverPayoutRequest.amount), 0)
    ).filter_by(
        driver_id=driver_id,
        status="PENDING"
    ).scalar()
    total_earned = Decimal(str(credits or 0))
    total_paid = Decimal(str(payouts or 0))
    pending_amount = Decimal(str(pending or 0))
    balance = total_earned - total_paid
    return {
        "total_earned": wallet_amount_json(total_earned),
        "total_paid": wallet_amount_json(total_paid),
        "balance": wallet_amount_json(balance),
        "reserved": wallet_amount_json(pending_amount),
        "available_balance": wallet_amount_json(balance - pending_amount)
    }


def wallet_transaction_json(entry, include_driver=False):
    result = {
        "id": entry.id,
        "entry_type": entry.entry_type,
        "amount": wallet_amount_json(entry.amount),
        "description": entry.description,
        "booking_id": entry.booking_id,
        "booking_route": (
            f"{entry.booking.pickup_location} → {entry.booking.drop_location}"
            if entry.booking else None
        ),
        "payout_request_id": entry.payout_request_id,
        "created_at": entry.created_at.isoformat()
        if entry.created_at else None
    }
    if include_driver:
        result["driver"] = {
            "id": entry.driver.id,
            "name": entry.driver.name,
            "phone": entry.driver.phone
        }
    return result


def payout_request_json(payout, include_driver=False):
    result = {
        "id": payout.id,
        "amount": wallet_amount_json(payout.amount),
        "status": payout.status,
        "transfer_reference": payout.transfer_reference,
        "rejection_reason": payout.rejection_reason,
        "created_at": payout.created_at.isoformat()
        if payout.created_at else None,
        "reviewed_at": payout.reviewed_at.isoformat()
        if payout.reviewed_at else None
    }
    if include_driver:
        result["driver"] = {
            "id": payout.driver.id,
            "name": payout.driver.name,
            "phone": payout.driver.phone
        }
    return result


@app.get("/api/driver/wallet")
@jwt_required()
@approved_driver_required
def driver_wallet():
    driver = get_current_driver()
    if not driver:
        return jsonify({"message": "Driver not found."}), 404

    try:
        transactions = DriverWalletTransaction.query.filter_by(
            driver_id=driver.id
        ).order_by(
            DriverWalletTransaction.created_at.desc(),
            DriverWalletTransaction.id.desc()
        ).limit(50).all()
        payout_requests = DriverPayoutRequest.query.filter_by(
            driver_id=driver.id
        ).order_by(
            DriverPayoutRequest.created_at.desc(),
            DriverPayoutRequest.id.desc()
        ).limit(50).all()
        return jsonify({
            "currency": WALLET_CURRENCY,
            "wallet": driver_wallet_totals(driver.id),
            "transactions": [
                wallet_transaction_json(item) for item in transactions
            ],
            "payout_requests": [
                payout_request_json(item) for item in payout_requests
            ]
        }), 200
    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Driver wallet retrieval failed.")
        return jsonify({
            "message": "Database error while loading the driver wallet."
        }), 500


@app.post("/api/driver/wallet/payout-requests")
@jwt_required()
@approved_driver_required
def driver_create_payout_request():
    driver = get_current_driver()
    if not driver:
        return jsonify({"message": "Driver not found."}), 404

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"message": "A valid payout amount is required."}), 400
    amount = parse_wallet_amount(data.get("amount"))
    if amount is None:
        return jsonify({
            "message": "Enter a positive amount with at most two decimal places."
        }), 400

    try:
        locked_driver = Driver.query.filter_by(
            id=driver.id,
            is_active=True,
            is_deleted=False
        ).with_for_update().first()
        if not locked_driver:
            return jsonify({"message": "Driver account is inactive."}), 403

        totals = driver_wallet_totals(locked_driver.id)
        if amount > Decimal(totals["available_balance"]):
            return jsonify({
                "message": "The requested amount exceeds your available balance."
            }), 400

        payout = DriverPayoutRequest(
            driver_id=locked_driver.id,
            amount=amount,
            status="PENDING"
        )
        db.session.add(payout)
        db.session.commit()
        return jsonify({
            "message": "Payout request submitted for Admin review.",
            "payout_request": payout_request_json(payout)
        }), 201
    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Driver payout request creation failed.")
        return jsonify({
            "message": "Database error while creating the payout request."
        }), 500


@app.get("/api/admin/wallet")
@jwt_required()
def admin_wallet():
    if not current_admin():
        return jsonify({"message": "Unauthorized admin request."}), 403
    try:
        credits = db.session.query(
            db.func.coalesce(db.func.sum(DriverWalletTransaction.amount), 0)
        ).filter_by(entry_type="EARNING").scalar()
        payouts = db.session.query(
            db.func.coalesce(db.func.sum(DriverWalletTransaction.amount), 0)
        ).filter_by(entry_type="PAYOUT").scalar()
        pending_amount = db.session.query(
            db.func.coalesce(db.func.sum(DriverPayoutRequest.amount), 0)
        ).filter_by(status="PENDING").scalar()
        pending_count = DriverPayoutRequest.query.filter_by(
            status="PENDING"
        ).count()

        transactions = DriverWalletTransaction.query.order_by(
            DriverWalletTransaction.created_at.desc(),
            DriverWalletTransaction.id.desc()
        ).limit(100).all()
        payout_requests = DriverPayoutRequest.query.order_by(
            DriverPayoutRequest.created_at.desc(),
            DriverPayoutRequest.id.desc()
        ).limit(100).all()
        eligible_bookings = Booking.query.join(
            Driver,
            Driver.id == Booking.driver_id
        ).join(
            DriverApplication,
            DriverApplication.driver_id == Driver.id
        ).filter(
            Booking.status == "completed",
            Driver.is_active.is_(True),
            Driver.is_deleted.is_(False),
            DriverApplication.status == "APPROVED",
            ~db.session.query(DriverWalletTransaction.id).filter(
                DriverWalletTransaction.booking_id == Booking.id
            ).exists()
        ).order_by(
            Booking.created_at.desc(),
            Booking.id.desc()
        ).limit(100).all()

        return jsonify({
            "currency": WALLET_CURRENCY,
            "summary": {
                "total_earnings_recorded": wallet_amount_json(credits),
                "total_payouts_recorded": wallet_amount_json(payouts),
                "pending_payout_amount": wallet_amount_json(pending_amount),
                "pending_payout_count": pending_count
            },
            "transactions": [
                wallet_transaction_json(item, include_driver=True)
                for item in transactions
            ],
            "payout_requests": [
                payout_request_json(item, include_driver=True)
                for item in payout_requests
            ],
            "eligible_bookings": [{
                "id": booking.id,
                "driver": {
                    "id": booking.driver.id,
                    "name": booking.driver.name,
                    "phone": booking.driver.phone
                },
                "pickup_location": booking.pickup_location,
                "drop_location": booking.drop_location
            } for booking in eligible_bookings]
        }), 200
    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Admin wallet data loading failed.")
        return jsonify({
            "message": "Database error while loading wallet records."
        }), 500


@app.post("/api/admin/wallet/earnings")
@jwt_required()
def admin_record_driver_earning():
    admin = current_admin()
    if not admin:
        return jsonify({"message": "Unauthorized admin request."}), 403

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"message": "Valid earning details are required."}), 400

    amount = parse_wallet_amount(data.get("amount"))
    if amount is None:
        return jsonify({
            "message": "Enter a positive amount with at most two decimal places."
        }), 400
    raw_booking_id = data.get("booking_id")
    if raw_booking_id is None or isinstance(raw_booking_id, bool):
        return jsonify({"message": "Select a valid completed booking."}), 400
    try:
        booking_id = int(raw_booking_id)
    except (TypeError, ValueError):
        return jsonify({"message": "Select a valid completed booking."}), 400
    if booking_id < 1:
        return jsonify({"message": "Select a valid completed booking."}), 400
    description = str(data.get("description", "")).strip()
    if not description or len(description) > 240:
        return jsonify({
            "message": "Add a settlement note of at most 240 characters."
        }), 400

    try:
        booking = Booking.query.filter_by(
            id=booking_id
        ).with_for_update().first()
        if not booking:
            return jsonify({"message": "Booking not found."}), 404
        if booking.status != "completed" or not booking.driver_id:
            return jsonify({
                "message": "Earnings can only be recorded for an assigned completed ride."
            }), 409
        driver = db.session.get(Driver, booking.driver_id)
        application = DriverApplication.query.filter_by(
            driver_id=booking.driver_id
        ).first()
        if (
            not driver
            or driver.is_deleted
            or not driver.is_active
            or not application
            or application.status != "APPROVED"
        ):
            return jsonify({
                "message": "The assigned driver is not currently approved and active."
            }), 409
        existing = DriverWalletTransaction.query.filter_by(
            booking_id=booking.id
        ).first()
        if existing:
            return jsonify({
                "message": "Earnings have already been recorded for this booking."
            }), 409

        transaction = DriverWalletTransaction(
            driver_id=driver.id,
            entry_type="EARNING",
            amount=amount,
            booking_id=booking.id,
            description=description,
            created_by_admin_id=admin.id
        )
        db.session.add(transaction)
        db.session.commit()
        return jsonify({
            "message": "Verified driver earning recorded.",
            "transaction": wallet_transaction_json(
                transaction,
                include_driver=True
            )
        }), 201
    except IntegrityError:
        db.session.rollback()
        return jsonify({
            "message": "Earnings have already been recorded for this booking."
        }), 409
    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Admin driver earning record failed.")
        return jsonify({
            "message": "Database error while recording driver earnings."
        }), 500


@app.put("/api/admin/wallet/payout-requests/<int:payout_id>")
@jwt_required()
def admin_review_payout_request(payout_id):
    admin = current_admin()
    if not admin:
        return jsonify({"message": "Unauthorized admin request."}), 403

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"message": "Choose a payout review action."}), 400
    action = str(data.get("status", "")).strip().upper()
    if action not in {"PAID", "REJECTED"}:
        return jsonify({"message": "Choose PAID or REJECTED."}), 400

    reference = str(data.get("transfer_reference", "")).strip()
    reason = str(data.get("rejection_reason", "")).strip()
    if action == "PAID" and (not reference or len(reference) > 120):
        return jsonify({
            "message": "A valid manual transfer reference is required."
        }), 400
    if action == "REJECTED" and (not reason or len(reason) > 500):
        return jsonify({
            "message": "A rejection reason of at most 500 characters is required."
        }), 400

    try:
        payout = DriverPayoutRequest.query.filter_by(
            id=payout_id
        ).with_for_update().first()
        if not payout:
            return jsonify({"message": "Payout request not found."}), 404
        if payout.status != "PENDING":
            return jsonify({
                "message": "This payout request has already been reviewed."
            }), 409

        driver = Driver.query.filter_by(
            id=payout.driver_id,
            is_active=True,
            is_deleted=False
        ).with_for_update().first()
        if not driver:
            return jsonify({"message": "Driver account is inactive."}), 409

        payout.status = action
        payout.reviewed_by_admin_id = admin.id
        payout.reviewed_at = datetime.now(timezone.utc).replace(tzinfo=None)
        if action == "PAID":
            totals = driver_wallet_totals(driver.id)
            if payout.amount > Decimal(totals["balance"]):
                db.session.rollback()
                return jsonify({
                    "message": "The driver wallet no longer has enough balance for this payout."
                }), 409
            payout.transfer_reference = reference
            payout.rejection_reason = None
            db.session.add(DriverWalletTransaction(
                driver_id=driver.id,
                entry_type="PAYOUT",
                amount=payout.amount,
                payout_request_id=payout.id,
                description=f"Admin-confirmed manual payout #{payout.id}",
                created_by_admin_id=admin.id
            ))
        else:
            payout.transfer_reference = None
            payout.rejection_reason = reason

        db.session.commit()
        return jsonify({
            "message": (
                "Manual payout recorded as paid."
                if action == "PAID"
                else "Payout request rejected."
            ),
            "payout_request": payout_request_json(
                payout,
                include_driver=True
            )
        }), 200
    except IntegrityError:
        db.session.rollback()
        return jsonify({
            "message": "This payout request has already been processed."
        }), 409
    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Admin payout review failed.")
        return jsonify({
            "message": "Database error while reviewing the payout request."
        }), 500


# =====================================================
# 17. RUN APPLICATION
# =====================================================

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=5000,
        debug=True
    )