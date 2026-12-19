from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_HALF_UP


RATE_TIERS = (
    {"key": "1", "label": "1 km", "min_km": 1, "max_km": 1},
    {"key": "2-5", "label": "2-5 km", "min_km": 2, "max_km": 5},
    {"key": "6-10", "label": "6-10 km", "min_km": 6, "max_km": 10},
    {"key": "11+", "label": "Above 10 km", "min_km": 11, "max_km": None},
)

DEFAULT_RATES = {
    "bike": {"1": "10.00", "2-5": "8.00", "6-10": "6.00", "11+": "5.00"},
    "auto": {"1": "15.00", "2-5": "13.00", "6-10": "11.00", "11+": "10.00"},
    "car": {"1": "20.00", "2-5": "17.00", "6-10": "15.00", "11+": "15.00"},
}

VEHICLE_GROUPS = {
    "bike": "bike",
    "auto": "auto",
    "auto rickshaw": "auto",
    "sedan": "car",
    "economy": "car",
    "premium": "car",
    "car": "car",
    "suv": "car",
}

VEHICLE_CATEGORY_KEYS = ("bike", "auto", "sedan", "economy", "premium")

MAX_CUSTOMER_PASSENGERS = {
    "bike": 1,
    "auto": 4,
    "sedan": 4,
    "economy": 6,
    "premium": 6,
    "car": 4,
    "suv": 6,
}

PLATFORM_COMMISSION_RATE = Decimal("0.05")
MONEY_QUANTUM = Decimal("0.01")


class FareInputError(ValueError):
    pass


def vehicle_group_for(category):
    if not isinstance(category, str):
        raise FareInputError("Choose a supported vehicle category.")
    group = VEHICLE_GROUPS.get(category.strip().lower())
    if not group:
        raise FareInputError("Choose a supported vehicle category.")
    return group


def passenger_limit_for(category):
    if not isinstance(category, str):
        raise FareInputError("Choose a supported vehicle category.")
    limit = MAX_CUSTOMER_PASSENGERS.get(category.strip().lower())
    if limit is None:
        raise FareInputError("Choose a supported vehicle category.")
    return limit


def billable_distance_km(distance_meters):
    if isinstance(distance_meters, bool):
        raise FareInputError("A valid road-route distance is required.")
    try:
        distance = Decimal(str(distance_meters))
    except (InvalidOperation, TypeError, ValueError):
        raise FareInputError("A valid road-route distance is required.")
    if not distance.is_finite() or distance <= 0:
        raise FareInputError("The route distance must be greater than zero.")
    return max(
        1,
        int((distance / Decimal("1000")).to_integral_value(
            rounding=ROUND_CEILING
        ))
    )


def rate_tier_for(distance_km):
    for tier in RATE_TIERS:
        if distance_km >= tier["min_km"] and (
            tier["max_km"] is None or distance_km <= tier["max_km"]
        ):
            return tier
    raise FareInputError("No price band is configured for this distance.")


def money(value):
    return Decimal(str(value)).quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)


def calculate_fare(distance_meters, vehicle_category, passenger_count, rate):
    if isinstance(passenger_count, bool) or not isinstance(passenger_count, int):
        raise FareInputError("Passenger count must be a whole number.")
    passenger_limit = passenger_limit_for(vehicle_category)
    if passenger_count < 1 or passenger_count > passenger_limit:
        raise FareInputError(
            f"Choose between 1 and {passenger_limit} passengers for this vehicle."
        )

    distance_km = billable_distance_km(distance_meters)
    tier = rate_tier_for(distance_km)
    try:
        rate_per_km = Decimal(str(rate))
    except (InvalidOperation, TypeError, ValueError):
        raise FareInputError("The configured rate is invalid.")
    if not rate_per_km.is_finite() or rate_per_km <= 0:
        raise FareInputError("The configured rate is invalid.")

    fare = money(rate_per_km * distance_km * passenger_count)
    commission = money(fare * PLATFORM_COMMISSION_RATE)
    driver_share = money(fare - commission)

    return {
        "distance_km": distance_km,
        "tier_key": tier["key"],
        "rate_per_km_per_person": format(rate_per_km, "f"),
        "passenger_count": passenger_count,
        "fare": format(fare, "f"),
        "commission_rate_percent": "5.00",
        "platform_commission": format(commission, "f"),
        "driver_share": format(driver_share, "f"),
        "currency": "INR",
    }
