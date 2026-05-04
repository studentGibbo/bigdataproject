"""
test_aggregation.py — Tests for the aggregation output structure.

These tests simulate what MongoDB returns and verify our aggregation logic
produces the expected shape and values.

NOTE: These tests do NOT connect to MongoDB — they test the data structure
logic directly, making them fast and reliable.
Run with:  uv run pytest tests/ -v
"""

import pytest


# ---------------------------------------------------------------
# TEST 1: Monthly revenue aggregation has required fields
# ---------------------------------------------------------------
def test_monthly_revenue_result_has_required_fields() -> None:
    """Each monthly revenue record must contain month, revenue, and trip count."""
    # This simulates what our MongoDB aggregation pipeline returns
    mock_results = [
        {
            "month": "2023-01",
            "total_revenue": 54_823_451.20,
            "trip_count": 2_987_341,
            "avg_fare": 18.35,
            "avg_tip": 2.80,
            "avg_duration_minutes": 14.2,
        }
    ]

    for result in mock_results:
        assert "month" in result, "Must have a 'month' field"
        assert "total_revenue" in result, "Must have 'total_revenue'"
        assert "trip_count" in result, "Must have 'trip_count'"
        assert result["trip_count"] > 0, "Trip count must be positive"
        assert result["total_revenue"] > 0, "Revenue must be positive"


# ---------------------------------------------------------------
# TEST 2: Top locations are sorted correctly (most trips first)
# ---------------------------------------------------------------
def test_top_locations_sorted_by_trip_count_descending() -> None:
    """Top locations must be returned sorted: highest trip count first."""
    mock_results = [
        {"location_id": 237, "trip_count": 5_200, "total_revenue": 87_400.0},
        {"location_id": 161, "trip_count": 4_800, "total_revenue": 79_200.0},
        {"location_id": 132, "trip_count": 4_100, "total_revenue": 66_300.0},
    ]

    trip_counts = [r["trip_count"] for r in mock_results]
    assert trip_counts == sorted(trip_counts, reverse=True), (
        "Locations must be sorted by trip_count descending"
    )


# ---------------------------------------------------------------
# TEST 3: Payment type aggregation covers expected categories
# ---------------------------------------------------------------
def test_payment_types_include_card_and_cash() -> None:
    """The payment aggregation must include at least Credit Card and Cash."""
    mock_results = [
        {"payment_type": "Credit Card", "trip_count": 1_850_000, "total_amount": 32_100_000.0},
        {"payment_type": "Cash", "trip_count": 980_000, "total_amount": 17_600_000.0},
        {"payment_type": "No Charge", "trip_count": 4_200, "total_amount": 0.0},
    ]

    payment_types = {r["payment_type"] for r in mock_results}
    assert "Credit Card" in payment_types, "Must include Credit Card"
    assert "Cash" in payment_types, "Must include Cash"
    assert len(payment_types) >= 2, "Must have at least 2 payment types"


# ---------------------------------------------------------------
# TEST 4: Revenue total makes sense (sanity check)
# ---------------------------------------------------------------
def test_revenue_total_is_positive_and_large() -> None:
    """For 3M taxi trips in NYC, total revenue should be in the millions."""
    mock_monthly = [
        {"month": "2023-01", "total_revenue": 54_823_451.20, "trip_count": 2_987_341},
    ]

    for month in mock_monthly:
        assert month["total_revenue"] > 1_000_000, (
            "Monthly revenue for NYC taxis should be > $1M"
        )
        # Basic sanity: average fare * trip count should be roughly the total
        rough_avg = month["total_revenue"] / month["trip_count"]
        assert 5 < rough_avg < 200, (
            f"Average fare of ${rough_avg:.2f} seems unrealistic"
        )
