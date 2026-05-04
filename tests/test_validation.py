"""
test_validation.py — Tests for the Pydantic TripRecord model.

These tests verify that our schema validation catches bad data correctly.
Run with:  uv run pytest tests/ -v
"""

from datetime import datetime

import pytest
from pydantic import ValidationError

from app.models import TripRecord


def _valid_trip(**overrides: object) -> dict:
    """Returns a dict of valid trip data. Override individual fields to test edge cases."""
    base: dict = {
        "pickup_datetime": datetime(2023, 1, 15, 10, 0, 0),
        "dropoff_datetime": datetime(2023, 1, 15, 10, 20, 0),
        "passenger_count": 1,
        "trip_distance": 2.5,
        "fare_amount": 12.00,
        "tip_amount": 2.50,
        "total_amount": 14.50,
        "payment_type": 1,
        "PULocationID": 161,
        "DOLocationID": 237,
    }
    base.update(overrides)
    return base


# ---------------------------------------------------------------
# TEST 1: A valid trip should pass without errors
# ---------------------------------------------------------------
def test_valid_trip_passes_validation() -> None:
    """A correctly formed trip record must pass Pydantic validation."""
    record = TripRecord(**_valid_trip())

    assert record.fare_amount == 12.00
    assert record.trip_distance == 2.5
    assert record.PULocationID == 161


# ---------------------------------------------------------------
# TEST 2: Negative fare should raise ValidationError
# ---------------------------------------------------------------
def test_negative_fare_raises_error() -> None:
    """A trip with a negative fare must be rejected by Pydantic."""
    with pytest.raises(ValidationError) as exc_info:
        TripRecord(**_valid_trip(fare_amount=-10.00))

    # Confirm the error message mentions the fare field
    assert "fare_amount" in str(exc_info.value)


# ---------------------------------------------------------------
# TEST 3: Zero trip distance should raise ValidationError
# ---------------------------------------------------------------
def test_zero_distance_raises_error() -> None:
    """A trip with trip_distance = 0 must be rejected."""
    with pytest.raises(ValidationError) as exc_info:
        TripRecord(**_valid_trip(trip_distance=0.0))

    assert "trip_distance" in str(exc_info.value)


# ---------------------------------------------------------------
# TEST 4: Dropoff before pickup should raise ValidationError
# ---------------------------------------------------------------
def test_dropoff_before_pickup_raises_error() -> None:
    """A trip that ends before it starts is physically impossible — must be rejected."""
    with pytest.raises(ValidationError):
        TripRecord(**_valid_trip(
            pickup_datetime=datetime(2023, 1, 15, 10, 30, 0),
            dropoff_datetime=datetime(2023, 1, 15, 10, 0, 0),  # Earlier than pickup!
        ))


# ---------------------------------------------------------------
# TEST 5: Optional fields (passenger_count, payment_type) can be None
# ---------------------------------------------------------------
def test_optional_fields_can_be_none() -> None:
    """passenger_count and payment_type are allowed to be missing (None)."""
    record = TripRecord(**_valid_trip(passenger_count=None, payment_type=None))

    assert record.passenger_count is None
    assert record.payment_type is None
