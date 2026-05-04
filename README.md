# NYC Yellow Taxi Trip Analytics Pipeline

A Big Data pipeline that processes **3 million NYC taxi trips** using MongoDB, Python, and Pandas — then displays the results in an interactive Streamlit dashboard.

---

## What This Project Does

This project answers three real business questions using NYC taxi data:

1. **How does taxi revenue change over time?**
2. **Which pickup locations are the busiest in New York City?**
3. **How are customers paying for their rides?**

The data flows through three stages — Raw → Clean → Aggregated — before being displayed in a live dashboard.

---

## Platform Choice — Why MongoDB?

We chose **MongoDB** because:

- Taxi trip records are semi-structured documents — some trips are missing passenger counts or payment info. MongoDB handles missing fields naturally without needing empty columns like a spreadsheet would.
- MongoDB is built for high-volume data. Inserting and querying 3 million documents is a core use case.
- Its built-in aggregation pipeline (like `$group` and `$sum`) made summarizing millions of trips fast and clean.
- No joins needed — each trip is one self-contained document.

---

## Dataset

| Field | Value |
|---|---|
| Source | NYC Taxi & Limousine Commission (TLC) |
| File | yellow_tripdata_2023-01.parquet |
| Size | ~500 MB |
| Rows | 3,066,766 |
| Columns used | 10 |
| Format | Apache Parquet |

**Columns:** pickup_datetime, dropoff_datetime, passenger_count, trip_distance, fare_amount, tip_amount, total_amount, payment_type, PULocationID, DOLocationID

The dataset is real and messy — it contains negative fares, zero-distance trips, duplicate records, and corrupted dates. That's what makes it a good Big Data project.

---

## Architecture

```
NYC TLC Parquet File  (~500MB, 3M rows)
         |
         v
   [ ingestion.py ]
   Download + load into MongoDB
         |
         v
MongoDB: raw_trips  (3,066,766 documents)
   Index on: pickup_datetime
         |
         v
   [ cleaning.py + Pandas ]
   Remove duplicates, bad fares,
   zero-distance trips, wrong dates.
   Validate with Pydantic.
   Add trip_duration_minutes field.
         |
         v
MongoDB: clean_trips  (~2.9M documents)
   Indexes on: pickup_datetime, pickup_month, payment_type
         |
         v
   [ aggregation.py ]
   3 MongoDB aggregation pipelines
         |
         v
MongoDB: agg_monthly_revenue
         agg_top_locations
         agg_payment_types
         |
         v
   [ dashboard.py ]
   Streamlit reads from MongoDB
   → 3 interactive charts
```

See [`architecture/architecture.md`](architecture/architecture.md) for the full Mermaid diagram.

**Docker Setup:** MongoDB and Mongo-Express run in Docker Compose. Python runs locally.

---

## Setup Instructions

### What you need installed first

- [Docker Desktop](https://www.docker.com/products/docker-desktop/)
- [uv](https://docs.astral.sh/uv/) — Python package manager

### Step 1 — Get the code

```bash
git clone <your-repo-url>
cd nyc-taxi-analytics
```

### Step 2 — Set up environment file

```bash
cp .env.example .env
```

### Step 3 — Start MongoDB

```bash
docker compose up -d
```

MongoDB will be available at `localhost:27017`.
Mongo-Express browser UI will be at `http://localhost:8081` (user: admin / admin123).

### Step 4 — Install Python dependencies

```bash
uv sync --extra dev
```

---

## How to Run the Pipeline

```bash
uv run python -m app.main
```

This runs all three stages automatically:
1. Downloads the dataset (~500MB, first run only)
2. Loads 3M records into MongoDB
3. Cleans and transforms the data
4. Creates 3 aggregation summaries

**First run:** ~5–10 minutes  
**Subsequent runs:** ~5 minutes (download is skipped)

---

## How to View the Dashboard

```bash
uv run streamlit run app/dashboard.py
```

Open your browser to `http://localhost:8501`

---

## How to Run Tests

```bash
uv run pytest tests/ -v
```

All 13 tests should pass.

---

## How to Run Type Checking

```bash
uv run mypy app/ --ignore-missing-imports
```

---

## Pipeline Stages Explained

### Raw Layer
- Downloads the parquet file from NYC TLC
- Loads all 3,066,766 rows into MongoDB `raw_trips` collection as-is
- Creates an index on `pickup_datetime` for fast date queries
- No cleaning — this is the original data

### Clean Layer
Reads from raw, applies these steps with Pandas:
- **Remove duplicates** — same pickup time + location = duplicate trip
- **Remove negative fares** — real fares are always positive
- **Remove zero-distance trips** — likely sensor errors
- **Remove wrong dates** — trips outside January 2023 are corrupted records
- **Handle missing values** — default passenger_count to 1
- **Normalize payment type** — convert code `1` to readable label `"Credit Card"`
- **Add trip_duration_minutes** — calculated from dropoff minus pickup time
- **Pydantic validation** — validate sample rows against schema; log failures

### Aggregated Layer
Three MongoDB aggregation pipelines stored back into the database:
1. `agg_monthly_revenue` — total revenue, trip count, average fare per month
2. `agg_top_locations` — top 20 pickup zones ranked by trip count
3. `agg_payment_types` — trip count and revenue split by payment method

---

## Indexing and Performance

**Index:** `pickup_datetime` on both `raw_trips` and `clean_trips`

**Why:** Almost every useful query filters or sorts by date. Without an index, MongoDB reads all 3 million documents every time. With a B-tree index, it jumps directly to the matching rows.

**Measured improvement logged by the pipeline:**
```
Query time — before index: 1.9538s | after index: 0.1493s
```
That is a **13x speedup** on a simple date query.

---

## Reliability Feature

**Bad-record logging** — any row that fails validation or a business rule is written to `logs/bad_records.log` with a timestamp and reason. The pipeline never crashes — it logs the bad row and moves on.

Example entry:
```
2026-05-03 22:21:13  NEGATIVE FARE: fare=-2.50 | record={...}
```

---

## Business Questions Answered

| Question | Chart | Key Finding |
|---|---|---|
| How does revenue change over time? | Line chart | ~$81M total revenue in January 2023 across 2.9M trips |
| Which zones are busiest? | Bar chart | Midtown and airport zones dominate pickup volume |
| How do customers pay? | Pie chart | Majority pay by credit card; cash is second |

---

## Screenshots

### Chart 1 — Monthly Revenue Trend
![Monthly Revenue](screenshots/chart1.png)

### Chart 2 — Top Pickup Locations
![Top Locations](screenshots/chart2.png)

### Chart 3 — Payment Type Distribution
![Payment Types](screenshots/chart3.png)

---

## Project Structure

```
nyc-taxi-analytics/
├── docker-compose.yml       ← Starts MongoDB + Mongo-Express
├── pyproject.toml           ← Project dependencies (UV)
├── .env.example             ← Environment variable template
├── README.md
├── architecture/
│   └── architecture.md      ← Mermaid architecture diagram
├── logs/
│   ├── pipeline.log         ← Created when pipeline runs
│   └── bad_records.log      ← Invalid rows logged here
├── screenshots/             ← Add dashboard screenshots here
├── app/
│   ├── config.py            ← All settings in one place
│   ├── database.py          ← MongoDB connection
│   ├── models.py            ← Pydantic TripRecord schema
│   ├── ingestion.py         ← Download + load raw data
│   ├── cleaning.py          ← Clean and transform data
│   ├── aggregation.py       ← 3 aggregation pipelines
│   ├── dashboard.py         ← Streamlit dashboard
│   └── main.py              ← Pipeline entry point
└── tests/
    ├── test_cleaning.py     ← Tests for cleaning logic
    ├── test_validation.py   ← Tests for Pydantic validation
    └── test_aggregation.py  ← Tests for aggregation structure
```

---

## Team Members

- [Add your name]
- [Add teammate name]
