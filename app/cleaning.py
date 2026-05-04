"""
cleaning.py — Reads from raw_trips, cleans the data, writes to clean_trips.

This is Step 2 of the pipeline (the "Clean Layer").

What we do here:
  1. Remove duplicate rows
  2. Handle missing values
  3. Remove invalid business records (negative fares, zero-distance trips)
  4. Standardize date/time format
  5. Normalize text (payment type as a readable label)
  6. Validate each row with Pydantic — log failures to bad_records.log
  7. Derive new fields (trip_duration_minutes)
  8. Write the clean data back to MongoDB

WHY remove negative fares?
  A fare of -$10 is a data error. Real taxi fares are always positive.
  Keeping them would make our revenue calculations wrong.

WHY remove zero-distance trips?
  A trip with 0 miles is likely a test transaction or sensor error.
  It would skew our "top locations" and duration statistics.
"""

import logging
from typing import Any

import pandas as pd
from pydantic import ValidationError

from app.config import (
    BATCH_SIZE,
    BAD_RECORDS_LOG,
    CLEAN_COLLECTION,
    RAW_COLLECTION,
)
from app.database import get_db
from app.models import TripRecord

logger = logging.getLogger(__name__)

# This logger writes ONLY to bad_records.log (set up in main.py)
bad_records_logger = logging.getLogger("bad_records")

# Map numeric payment codes to human-readable labels
PAYMENT_LABELS: dict[int, str] = {
    1: "Credit Card",
    2: "Cash",
    3: "No Charge",
    4: "Dispute",
    5: "Unknown",
    6: "Voided Trip",
}


def clean_data() -> dict[str, int]:
    """
    Read all raw records, apply cleaning rules, write clean records back to MongoDB.

    Returns a dictionary of statistics so main.py can log a summary.
    """
    db = get_db()
    raw_col = db[RAW_COLLECTION]
    clean_col = db[CLEAN_COLLECTION]

    clean_col.drop()
    logger.info("Dropped existing clean_trips collection — starting fresh.")

    # --- Load everything into a pandas DataFrame ---
    total_raw = raw_col.count_documents({})
    logger.info("Loading %d raw records from MongoDB into memory...", total_raw)

    cursor = raw_col.find({}, {"_id": 0})   # _id: 0 means "don't return the MongoDB ID field"
    df = pd.DataFrame(list(cursor))
    logger.info("DataFrame loaded: %d rows, %d columns.", len(df), len(df.columns))

    stats: dict[str, int] = {"total_raw": total_raw}

    # ---------------------------------------------------------------
    # STEP 1: Remove duplicates
    # Two rows with the same pickup time + same pickup/dropoff location
    # are almost certainly the same trip entered twice.
    # ---------------------------------------------------------------
    before = len(df)
    df = df.drop_duplicates(subset=["pickup_datetime", "PULocationID", "DOLocationID"])
    stats["duplicates_removed"] = before - len(df)
    logger.info("After dedup: removed %d duplicates, %d rows remain.", stats["duplicates_removed"], len(df))

    # ---------------------------------------------------------------
    # STEP 2: Handle missing values
    # passenger_count is often missing — default to 1 (most trips have 1 passenger)
    # tip_amount can be missing for cash trips — default to 0
    # ---------------------------------------------------------------
    df["passenger_count"] = df["passenger_count"].fillna(1).astype(int)
    df["tip_amount"] = df["tip_amount"].fillna(0.0)

    # ---------------------------------------------------------------
    # STEP 3: Standardize datetime types
    # MongoDB may return datetimes already, but we force proper datetime dtype
    # ---------------------------------------------------------------
    df["pickup_datetime"] = pd.to_datetime(df["pickup_datetime"])
    df["dropoff_datetime"] = pd.to_datetime(df["dropoff_datetime"])

    # ---------------------------------------------------------------
    # STEP 4: Remove negative fares (business rule)
    # ---------------------------------------------------------------
    negative_fare_mask = df["fare_amount"] < 0
    negative_count = negative_fare_mask.sum()
    if negative_count > 0:
        bad_sample = df[negative_fare_mask].head(5).to_dict("records")
        for record in bad_sample:
            bad_records_logger.warning("NEGATIVE FARE: fare=%.2f | record=%s", record.get("fare_amount"), record)
        logger.info("Removing %d records with negative fare_amount.", negative_count)
    df = df[~negative_fare_mask]
    stats["negative_fare_removed"] = int(negative_count)

    # ---------------------------------------------------------------
    # STEP 5: Remove zero-distance trips (business rule)
    # ---------------------------------------------------------------
    zero_dist_mask = df["trip_distance"] <= 0
    zero_count = zero_dist_mask.sum()
    if zero_count > 0:
        logger.info("Removing %d records with trip_distance <= 0.", zero_count)
    df = df[~zero_dist_mask]
    stats["zero_distance_removed"] = int(zero_count)

    # ---------------------------------------------------------------
    # STEP 5b: Remove trips with wrong dates (corrupted records)
    # Our file is January 2023 only. Any trip outside that month has
    # a bad datetime — a data entry error. These would break our charts.
    # ---------------------------------------------------------------
    valid_date_mask = (
        (df["pickup_datetime"] >= "2023-01-01") &
        (df["pickup_datetime"] < "2023-02-01")
    )
    bad_date_count = (~valid_date_mask).sum()
    if bad_date_count > 0:
        logger.info("Removing %d records with pickup dates outside January 2023.", bad_date_count)
    df = df[valid_date_mask]
    stats["bad_dates_removed"] = int(bad_date_count)

    # ---------------------------------------------------------------
    # STEP 6: Pydantic validation (must happen BEFORE we transform payment_type
    # from a number to a string — TripRecord still expects the original format)
    # We validate a sample of rows to catch structural issues.
    # Invalid rows are logged to bad_records.log — pipeline keeps running.
    # ---------------------------------------------------------------
    ORIGINAL_COLUMNS = [
        "pickup_datetime", "dropoff_datetime", "passenger_count",
        "trip_distance", "fare_amount", "tip_amount", "total_amount",
        "payment_type", "PULocationID", "DOLocationID",
    ]
    sample_size = min(2000, len(df))
    sample = df[ORIGINAL_COLUMNS].sample(sample_size, random_state=42)

    pydantic_errors = 0
    for _, row in sample.iterrows():
        record_dict = _row_to_dict(row)
        try:
            TripRecord(**record_dict)
        except (ValidationError, Exception) as e:
            pydantic_errors += 1
            bad_records_logger.warning("PYDANTIC VALIDATION FAILURE: %s | record=%s", e, record_dict)

    stats["pydantic_sample_errors"] = pydantic_errors
    logger.info(
        "Pydantic check on %d sample rows: %d passed, %d failed.",
        sample_size,
        sample_size - pydantic_errors,
        pydantic_errors,
    )

    # ---------------------------------------------------------------
    # STEP 7: Normalize payment_type from number to readable label
    # This is a "business transformation" — it makes the data meaningful
    # instead of just storing a number like "1" that nobody understands.
    # ---------------------------------------------------------------
    df["payment_type"] = (
        df["payment_type"]
        .map(PAYMENT_LABELS)
        .fillna("Unknown")
    )

    # ---------------------------------------------------------------
    # STEP 8: Derive trip_duration_minutes (new computed field)
    # This is a useful business field — duration tells us how long trips take.
    # We calculate it from the two datetime columns.
    # ---------------------------------------------------------------
    df["trip_duration_minutes"] = (
        (df["dropoff_datetime"] - df["pickup_datetime"]).dt.total_seconds() / 60
    ).round(2)

    # Remove trips with negative or implausibly long duration (>24 hours)
    df = df[(df["trip_duration_minutes"] > 0) & (df["trip_duration_minutes"] < 1440)]

    # ---------------------------------------------------------------
    # STEP 9: Add pickup_month column for aggregations
    # e.g. "2023-01"
    # ---------------------------------------------------------------
    df["pickup_month"] = df["pickup_datetime"].dt.strftime("%Y-%m")

    # ---------------------------------------------------------------
    # STEP 10: Write clean data to MongoDB in batches
    # ---------------------------------------------------------------
    stats["total_clean"] = len(df)
    logger.info("Writing %d clean records to MongoDB...", len(df))

    df = df.where(pd.notnull(df), None)   # Replace NaN → None for MongoDB
    records: list[dict[str, Any]] = df.to_dict("records")

    for i in range(0, len(records), BATCH_SIZE):
        batch = records[i : i + BATCH_SIZE]
        clean_col.insert_many(batch)
        if i % (BATCH_SIZE * 20) == 0 and i > 0:
            logger.info("  Written %d / %d clean records...", i, len(records))

    # --- Create indexes on the clean collection for fast queries ---
    clean_col.create_index("pickup_datetime")
    clean_col.create_index("pickup_month")
    clean_col.create_index("payment_type")
    logger.info("Created indexes on clean_trips: pickup_datetime, pickup_month, payment_type.")

    logger.info("Cleaning complete. Stats: %s", stats)
    return stats


def _row_to_dict(row: pd.Series) -> dict[str, Any]:  # type: ignore[type-arg]
    """Convert a pandas row to a plain dict with proper datetime types for Pydantic."""
    d = row.to_dict()
    # Pydantic needs Python datetime, not pandas Timestamp
    for key in ("pickup_datetime", "dropoff_datetime"):
        if key in d and hasattr(d[key], "to_pydatetime"):
            d[key] = d[key].to_pydatetime()
    return d
