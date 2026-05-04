"""
aggregation.py — Creates summary datasets and stores them in MongoDB.

This is Step 3 of the pipeline (the "Aggregated Layer").

We run MongoDB aggregation pipelines — these are like SQL GROUP BY queries
but written in MongoDB's format. The results are stored back into MongoDB
in their own collections so the Streamlit dashboard can read from them directly.

Why store aggregations separately?
  Querying raw data every time the dashboard loads would be slow.
  Pre-computed summaries load in milliseconds.

Aggregations we create:
  1. agg_monthly_revenue  — total revenue per month
  2. agg_top_locations    — top 20 pickup locations by trip count
  3. agg_payment_types    — distribution of payment methods
"""

import logging
from typing import Any

from pymongo.collection import Collection
from pymongo.database import Database

from app.config import (
    AGG_LOCATIONS,
    AGG_MONTHLY,
    AGG_PAYMENTS,
    CLEAN_COLLECTION,
)
from app.database import get_db

logger = logging.getLogger(__name__)


def run_aggregations() -> None:
    """Run all three aggregations and store results in MongoDB."""
    db = get_db()
    clean_col = db[CLEAN_COLLECTION]

    _agg_monthly_revenue(db, clean_col)
    _agg_top_locations(db, clean_col)
    _agg_payment_types(db, clean_col)

    logger.info("All 3 aggregations complete.")


# ---------------------------------------------------------------
# AGGREGATION 1: Monthly Revenue
#
# Business question: "How does taxi revenue vary over time?"
# Why useful? Helps identify seasonal patterns and growth trends.
# ---------------------------------------------------------------
def _agg_monthly_revenue(db: Database, clean_col: Collection) -> None:  # type: ignore[type-arg]
    db[AGG_MONTHLY].drop()

    pipeline: list[dict[str, Any]] = [
        {
            "$group": {
                "_id": "$pickup_month",
                "total_revenue": {"$sum": "$total_amount"},
                "trip_count": {"$sum": 1},
                "avg_fare": {"$avg": "$fare_amount"},
                "avg_tip": {"$avg": "$tip_amount"},
                "avg_duration_minutes": {"$avg": "$trip_duration_minutes"},
            }
        },
        {"$sort": {"_id": 1}},   # Sort by month ascending
    ]

    results = list(clean_col.aggregate(pipeline))

    # Rename _id → month for readability
    for r in results:
        r["month"] = r.pop("_id")

    if results:
        db[AGG_MONTHLY].insert_many(results)

    logger.info(
        "Monthly revenue aggregation done: %d month(s) stored in '%s'.",
        len(results),
        AGG_MONTHLY,
    )


# ---------------------------------------------------------------
# AGGREGATION 2: Top Pickup Locations
#
# Business question: "Which pickup locations generate the most trips?"
# Why useful? Fleet operators use this to position drivers efficiently.
# ---------------------------------------------------------------
def _agg_top_locations(db: Database, clean_col: Collection) -> None:  # type: ignore[type-arg]
    db[AGG_LOCATIONS].drop()

    pipeline: list[dict[str, Any]] = [
        {
            "$group": {
                "_id": "$PULocationID",
                "trip_count": {"$sum": 1},
                "total_revenue": {"$sum": "$total_amount"},
                "avg_fare": {"$avg": "$fare_amount"},
            }
        },
        {"$sort": {"trip_count": -1}},   # Most trips first
        {"$limit": 20},                   # Top 20 only
    ]

    results = list(clean_col.aggregate(pipeline))

    for r in results:
        r["location_id"] = r.pop("_id")

    if results:
        db[AGG_LOCATIONS].insert_many(results)

    logger.info(
        "Top locations aggregation done: %d locations stored in '%s'.",
        len(results),
        AGG_LOCATIONS,
    )


# ---------------------------------------------------------------
# AGGREGATION 3: Payment Type Distribution
#
# Business question: "How are customers paying for trips?"
# Why useful? Helps understand cash vs card usage and potential fraud risk.
# ---------------------------------------------------------------
def _agg_payment_types(db: Database, clean_col: Collection) -> None:  # type: ignore[type-arg]
    db[AGG_PAYMENTS].drop()

    pipeline: list[dict[str, Any]] = [
        {
            "$group": {
                "_id": "$payment_type",
                "trip_count": {"$sum": 1},
                "total_amount": {"$sum": "$total_amount"},
                "avg_tip": {"$avg": "$tip_amount"},
            }
        },
        {"$sort": {"trip_count": -1}},
    ]

    results = list(clean_col.aggregate(pipeline))

    for r in results:
        r["payment_type"] = r.pop("_id")

    if results:
        db[AGG_PAYMENTS].insert_many(results)

    logger.info(
        "Payment types aggregation done: %d types stored in '%s'.",
        len(results),
        AGG_PAYMENTS,
    )
