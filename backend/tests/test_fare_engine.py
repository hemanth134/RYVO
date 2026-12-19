import unittest
from decimal import Decimal

from fare_engine import (
    DEFAULT_RATES,
    FareInputError,
    billable_distance_km,
    calculate_fare,
)


class FareEngineTests(unittest.TestCase):
    def test_billable_distance_rounds_up_with_one_kilometre_minimum(self):
        self.assertEqual(billable_distance_km(1), 1)
        self.assertEqual(billable_distance_km(1000), 1)
        self.assertEqual(billable_distance_km(1001), 2)

    def test_whole_trip_band_multiplies_rate_by_people_and_records_commission(self):
        quote = calculate_fare(
            distance_meters=7000,
            vehicle_category="bike",
            passenger_count=1,
            rate=DEFAULT_RATES["bike"]["6-10"]
        )
        self.assertEqual(quote["distance_km"], 7)
        self.assertEqual(Decimal(quote["fare"]), Decimal("42.00"))
        self.assertEqual(Decimal(quote["platform_commission"]), Decimal("2.10"))
        self.assertEqual(Decimal(quote["driver_share"]), Decimal("39.90"))

    def test_bike_capacity_excludes_driver(self):
        with self.assertRaises(FareInputError):
            calculate_fare(
                distance_meters=1000,
                vehicle_category="bike",
                passenger_count=2,
                rate=DEFAULT_RATES["bike"]["1"]
            )

    def test_invalid_route_distance_is_rejected(self):
        with self.assertRaises(FareInputError):
            billable_distance_km(0)


if __name__ == "__main__":
    unittest.main()
