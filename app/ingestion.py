"""
ingestion.py — Downloads the dataset and loads it into MongoDB (raw layer).

This is Step 1 of the pipeline. The data goes in exactly as it came from the
source — no cleaning, no filtering. We call this the "raw layer" because
it is a faithful copy of the original data.

Why store raw data first?
  If our cleaning logic has a bug later, we can always go back to the raw layer
  and re-run cleaning without re-downloading the 500MB file.
"""

import logging
import os
import time
from datetime import datetime

import pandas as pd
import requests

from app.config import (
    BATCH_SIZE,
    DATA_PATH,
    DATA_URL,
    RAW_COLLECTION,
)
from app.database import get_db

logger = logging.getLogger(__name__)

# The parquet file uses these column names; we rename to something cleaner.
COLUMN_RENAMES = {
    "tpep_pickup_datetime": "pickup_datetime",
    "tpep_dropoff_datetime": "dropoff_datetime",
}

# We only keep these columns — everything else is dropped.
KEEP_COLUMNS = [
    "pickup_datetime",
    "dropoff_datetime",
    "passenger_count",
    "trip_distance",
    "fare_amount",
    "tip_amount",
    "total_amount",
    "payment_type",
    "PULocationID",
    "DOLocationID",
]


def download_data() -> None:
    """
    Download the NYC TLC parquet file if it is not already on disk.
    Skips the download if the file already exists (saves time on re-runs).
    """
    os.makedirs("data", exist_ok=True)

    if os.path.exists(DATA_PATH):
        logger.info("Dataset already downloaded at %s — skipping download.", DATA_PATH)
        return

    logger.info("Downloading dataset from %s ...", DATA_URL)
    logger.info("This file is about 500 MB — please be patient.")

    response = requests.get(DATA_URL, stream=True, timeout=300)
    response.raise_for_status()

    with open(DATA_PATH, "wb") as f:
        downloaded = 0
        for chunk in response.iter_content(chunk_size=1024 * 1024):  # 1 MB chunks
            f.write(chunk)
            downloaded += len(chunk)
            if downloaded % (50 * 1024 * 1024) == 0:
                logger.info("  Downloaded %.0f MB so far...", downloaded / 1024 / 1024)

    logger.info("Download complete. Saved to %s", DATA_PATH)


def ingest_raw_data() -> int:
    """
    Load the parquet file into MongoDB raw_trips collection.

    Returns the total number of rows inserted.
    """
    db = get_db()
    collection = db[RAW_COLLECTION]

    # Drop and recreate so this step is idempotent (safe to re-run)
    collection.drop()
    logger.info("Dropped existing raw_trips collection — starting fresh.")

    # --- Load the parquet file ---
    logger.info("Reading parquet file from %s ...", DATA_PATH)
    df = pd.read_parquet(DATA_PATH)
    logger.info("Loaded %d rows from parquet file.", len(df))

    # --- Rename columns to our standard names ---
    df = df.rename(columns=COLUMN_RENAMES)

    # --- Keep only the columns we care about ---
    available = [c for c in KEEP_COLUMNS if c in df.columns]
    df = df[available]

    # --- Convert datetimes (parquet stores them as pandas Timestamps) ---
    df["pickup_datetime"] = pd.to_datetime(df["pickup_datetime"])
    df["dropoff_datetime"] = pd.to_datetime(df["dropoff_datetime"])

    # --- Replace NaN with None so MongoDB stores null, not NaN ---
    df = df.where(pd.notnull(df), None)

    # ---------------------------------------------------------------
    # PERFORMANCE DEMO: Show query time before creating the index.
    # We create the index AFTER inserting the data so we can measure
    # the difference.
    # ---------------------------------------------------------------

    # --- Insert in batches ---
    logger.info("Inserting %d records into MongoDB (batch size: %d)...", len(df), BATCH_SIZE)
    records = df.to_dict("records")
    total_inserted = 0

    for i in range(0, len(records), BATCH_SIZE):
        batch = records[i : i + BATCH_SIZE]
        collection.insert_many(batch)
        total_inserted += len(batch)

        if total_inserted % 500_000 == 0:
            logger.info("  Inserted %d / %d records...", total_inserted, len(records))

    logger.info("Raw ingestion complete: %d records inserted.", total_inserted)

    # ---------------------------------------------------------------
    # PERFORMANCE: Create an index on pickup_datetime.
    #
    # WHY? Many of our queries filter or sort by date. Without an index,
    # MongoDB scans every single document (a "collection scan"). With an
    # index, MongoDB jumps directly to the matching documents — like using
    # a book's index instead of reading every page.
    # ---------------------------------------------------------------

    # Measure query time BEFORE index
    test_date = datetime(2023, 1, 15)
    t0 = time.perf_counter()
    collection.find_one({"pickup_datetime": {"$gte": test_date}})
    time_before = time.perf_counter() - t0

    # Create the index
    collection.create_index("pickup_datetime")
    logger.info("Created index on pickup_datetime.")

    # Measure query time AFTER index
    t0 = time.perf_counter()
    collection.find_one({"pickup_datetime": {"$gte": test_date}})
    time_after = time.perf_counter() - t0

    logger.info(
        "Query time — before index: %.4fs | after index: %.4fs",
        time_before,
        time_after,
    )

    return total_inserted
