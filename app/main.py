"""
main.py — Entry point for the full data pipeline.

Run this once to:
  1. Download the dataset
  2. Load raw data into MongoDB
  3. Clean and transform the data
  4. Create aggregation summaries

After this runs, open the dashboard with:
  uv run streamlit run app/dashboard.py
"""

import logging
import os
import sys

from app.config import BAD_RECORDS_LOG, LOG_DIR, PIPELINE_LOG

# --- Create log directory before anything else ---
os.makedirs(LOG_DIR, exist_ok=True)

# ---------------------------------------------------------------
# LOGGING SETUP
#
# We set up TWO loggers:
#   1. pipeline.log  — general info about what the pipeline is doing
#   2. bad_records.log — records that failed validation or business rules
#
# This is a reliability feature: if something goes wrong with a record,
# it is logged and the pipeline keeps running instead of crashing.
# ---------------------------------------------------------------

# Main pipeline logger — writes to console AND pipeline.log
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(name)-25s  %(levelname)s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.FileHandler(PIPELINE_LOG, mode="w"),
        logging.StreamHandler(sys.stdout),
    ],
)

# Bad records logger — writes ONLY to bad_records.log
bad_records_logger = logging.getLogger("bad_records")
bad_records_logger.setLevel(logging.WARNING)
bad_records_logger.propagate = False   # Don't also write to console
_bad_handler = logging.FileHandler(BAD_RECORDS_LOG, mode="w")
_bad_handler.setFormatter(logging.Formatter("%(asctime)s  %(message)s"))
bad_records_logger.addHandler(_bad_handler)

# --- Import pipeline stages after logging is configured ---
from app.database import ping
from app.ingestion import download_data, ingest_raw_data
from app.cleaning import clean_data
from app.aggregation import run_aggregations

logger = logging.getLogger(__name__)


def main() -> None:
    logger.info("=" * 60)
    logger.info("  NYC Taxi Analytics Pipeline — Starting")
    logger.info("=" * 60)

    # --- Pre-flight: check MongoDB is reachable ---
    logger.info("Checking MongoDB connection...")
    if not ping():
        logger.error(
            "Cannot reach MongoDB at the configured URI. "
            "Make sure Docker is running: docker compose up -d"
        )
        sys.exit(1)
    logger.info("MongoDB is reachable. Starting pipeline.")

    # ---------------------------------------------------------------
    # STEP 1: Download dataset
    # ---------------------------------------------------------------
    logger.info("")
    logger.info("--- STEP 1: Download ---")
    download_data()

    # ---------------------------------------------------------------
    # STEP 2: Ingest raw data into MongoDB
    # ---------------------------------------------------------------
    logger.info("")
    logger.info("--- STEP 2: Raw Ingestion ---")
    raw_count = ingest_raw_data()
    logger.info("Raw layer complete: %d records in MongoDB.", raw_count)

    # ---------------------------------------------------------------
    # STEP 3: Clean the data
    # ---------------------------------------------------------------
    logger.info("")
    logger.info("--- STEP 3: Cleaning ---")
    stats = clean_data()
    logger.info(
        "Clean layer complete: %d clean records (removed %d duplicates, "
        "%d negative fares, %d zero-distance trips).",
        stats.get("total_clean", 0),
        stats.get("duplicates_removed", 0),
        stats.get("negative_fare_removed", 0),
        stats.get("zero_distance_removed", 0),
    )

    # ---------------------------------------------------------------
    # STEP 4: Run aggregations
    # ---------------------------------------------------------------
    logger.info("")
    logger.info("--- STEP 4: Aggregations ---")
    run_aggregations()

    # ---------------------------------------------------------------
    # DONE
    # ---------------------------------------------------------------
    logger.info("")
    logger.info("=" * 60)
    logger.info("  Pipeline complete!")
    logger.info("  Logs:          %s", PIPELINE_LOG)
    logger.info("  Bad records:   %s", BAD_RECORDS_LOG)
    logger.info("  Dashboard:     uv run streamlit run app/dashboard.py")
    logger.info("  Mongo UI:      http://localhost:8081")
    logger.info("=" * 60)

    print("\nAll done! Launch the dashboard with:")
    print("  uv run streamlit run app/dashboard.py\n")


if __name__ == "__main__":
    main()
