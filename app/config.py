"""
config.py — All project settings in one place.

Why do this? Keeps settings out of your code files. If you need to change
the database name or file path, you only change it here, not in 5 different files.
"""

import os
from dotenv import load_dotenv

# Load variables from .env file (if it exists)
load_dotenv()

# --- MongoDB ---
MONGO_URI: str = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB: str = os.getenv("MONGO_DB", "nyc_taxi")

# --- Collection names ---
RAW_COLLECTION: str = "raw_trips"
CLEAN_COLLECTION: str = "clean_trips"
AGG_MONTHLY: str = "agg_monthly_revenue"
AGG_LOCATIONS: str = "agg_top_locations"
AGG_PAYMENTS: str = "agg_payment_types"

# --- Dataset ---
DATA_URL: str = (
    "https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2023-01.parquet"
)
DATA_PATH: str = "data/yellow_tripdata_2023-01.parquet"

# --- Logging ---
LOG_DIR: str = "logs"
PIPELINE_LOG: str = f"{LOG_DIR}/pipeline.log"
BAD_RECORDS_LOG: str = f"{LOG_DIR}/bad_records.log"

# --- Processing ---
BATCH_SIZE: int = 10_000   # Insert this many rows at once into MongoDB
