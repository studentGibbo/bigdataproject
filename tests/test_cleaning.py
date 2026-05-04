"""
test_cleaning.py — Tests for the cleaning logic.

These tests do NOT need MongoDB to run — they test the pandas logic directly.
Run with:  uv run pytest tests/ -v
"""

import pandas as pd
import pytest


# ---------------------------------------------------------------
# TEST 1: Duplicate removal
# We simulate two rows with the same pickup time + pickup/dropoff location.
# After deduplication, only one should remain.
# ---------------------------------------------------------------
def test_duplicate_removal_drops_one_row() -> None:
    """The dedup step should remove rows with identical pickup key."""
    data = [
        # Original trip
        {"pickup_datetime": "2023-01-15 10:00:00", "PULocationID": 161, "DOLocationID": 237,
         "trip_distance": 2.5, "fare_amount": 12.0},
        # Exact duplicate of the trip above
        {"pickup_datetime": "2023-01-15 10:00:00", "PULocationID": 161, "DOLocationID": 237,
         "trip_distance": 2.5, "fare_amount": 12.0},
        # Different trip — should survive
        {"pickup_datetime": "2023-01-15 11:30:00", "PULocationID": 48, "DOLocationID": 79,
         "trip_distance": 1.1, "fare_amount": 8.0},
    ]

    df = pd.DataFrame(data)
    before_count = len(df)

    df_clean = df.drop_duplicates(subset=["pickup_datetime", "PULocationID", "DOLocationID"])
    after_count = len(df_clean)

    assert before_count == 3, "Should start with 3 rows"
    assert after_count == 2, "Should end with 2 rows after removing 1 duplicate"
    assert (before_count - after_count) == 1, "Exactly 1 duplicate should be removed"


# ---------------------------------------------------------------
# TEST 2: Negative fare removal
# Negative fares are invalid business records and must be filtered out.
# ---------------------------------------------------------------
def test_negative_fare_removal() -> None:
    """Rows with fare_amount < 0 should be filtered out."""
    data = [
        {"fare_amount": 10.50},    # valid
        {"fare_amount": -5.00},    # INVALID — negative fare
        {"fare_amount": 0.00},     # valid (free ride or promo)
        {"fare_amount": 22.75},    # valid
    ]

    df = pd.DataFrame(data)
    df_filtered = df[df["fare_amount"] >= 0]

    assert len(df_filtered) == 3, "Should keep 3 valid rows"
    assert -5.00 not in df_filtered["fare_amount"].values, "Negative fare must be removed"


# ---------------------------------------------------------------
# TEST 3: Zero-distance trip removal
# A trip with 0 miles traveled is likely a sensor error or test transaction.
# ---------------------------------------------------------------
def test_zero_distance_removal() -> None:
    """Rows with trip_distance <= 0 should be filtered out."""
    data = [
        {"trip_distance": 0.0},    # INVALID — zero distance
        {"trip_distance": 1.5},    # valid
        {"trip_distance": -0.1},   # INVALID — negative distance
        {"trip_distance": 3.2},    # valid
        {"trip_distance": 0.8},    # valid
    ]

    df = pd.DataFrame(data)
    df_filtered = df[df["trip_distance"] > 0]

    assert len(df_filtered) == 3, "Should keep 3 valid rows"
    assert all(df_filtered["trip_distance"] > 0), "All remaining rows must have positive distance"


# ---------------------------------------------------------------
# TEST 4: Trip duration calculation
# trip_duration_minutes is a derived field we add during cleaning.
# ---------------------------------------------------------------
def test_trip_duration_calculation() -> None:
    """trip_duration_minutes should equal (dropoff - pickup) in minutes."""
    data = {
        "pickup_datetime": pd.to_datetime(["2023-01-15 10:00:00", "2023-01-15 14:30:00"]),
        "dropoff_datetime": pd.to_datetime(["2023-01-15 10:20:00", "2023-01-15 15:00:00"]),
    }
    df = pd.DataFrame(data)
    df["trip_duration_minutes"] = (
        (df["dropoff_datetime"] - df["pickup_datetime"]).dt.total_seconds() / 60
    ).round(2)

    assert df.loc[0, "trip_duration_minutes"] == 20.0, "First trip should be 20 minutes"
    assert df.loc[1, "trip_duration_minutes"] == 30.0, "Second trip should be 30 minutes"
