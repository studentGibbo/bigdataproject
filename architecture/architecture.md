# NYC Taxi Analytics — Architecture Diagram

This diagram shows the full data flow from source to visualization.

```mermaid
flowchart TD
    A["📦 Data Source\nNYC TLC Parquet File\n~3M rows / ~500MB\nyellow_tripdata_2023-01.parquet"]

    B["⬇️ Ingestion\ningestion.py\n• Download parquet via HTTP\n• Rename + select columns\n• Insert to MongoDB in batches\n• Create index on pickup_datetime"]

    C["🗄️ Raw Layer — MongoDB\nCollection: raw_trips\n~3M documents\nOriginal data, no changes"]

    D["🧹 Cleaning\ncleaning.py + Pandas\n• Remove duplicates\n• Handle missing values\n• Drop negative fares\n• Drop zero-distance trips\n• Normalize payment labels\n• Derive trip_duration_minutes\n• Pydantic schema validation\n• Log bad records → bad_records.log"]

    E["🗄️ Clean Layer — MongoDB\nCollection: clean_trips\n~2.9M documents\nIndexed on: pickup_datetime, pickup_month, payment_type"]

    F["📊 Aggregation\naggregation.py\n• MongoDB aggregation pipelines\n• 3 summary datasets"]

    G["🗄️ Aggregated Layer — MongoDB\nagg_monthly_revenue\nagg_top_locations\nagg_payment_types"]

    H["📈 Visualization\nStreamlit Dashboard\ndashboard.py\n• Revenue trend line chart\n• Top locations bar chart\n• Payment type pie chart"]

    A --> B
    B --> C
    C --> D
    D --> E
    E --> F
    F --> G
    G --> H
```

---

## System Components

| Component | Technology | Role |
|---|---|---|
| Data Platform | MongoDB 7.0 (Docker) | Stores all 3 layers |
| Admin UI | Mongo-Express (Docker) | Browse collections visually |
| Processing | Python + Pandas | Cleaning & transformation |
| Validation | Pydantic v2 | Schema enforcement |
| Dashboard | Streamlit + Plotly | Interactive charts |
| Type Checking | Mypy | Code correctness |
| Testing | PyTest | 3+ unit tests |

---

## MongoDB Structure

```
nyc_taxi (database)
├── raw_trips          ← Raw data as loaded from parquet
├── clean_trips        ← Cleaned, validated, enriched data
├── agg_monthly_revenue  ← Pre-computed: revenue by month
├── agg_top_locations    ← Pre-computed: top 20 pickup zones
└── agg_payment_types    ← Pre-computed: payment distribution
```

---

## Distribution / Architecture Type

This project runs as a **single-node MongoDB replica set** deployed via Docker Compose.

- MongoDB's replica set model is the foundation of its distributed architecture
- Even on one node, this gives us: oplog, read preferences, and replica-safe writes
- The architecture is designed to scale: sharding on `PULocationID` would horizontally distribute the data if traffic grew

---

## Indexing Decision

**Index on `pickup_datetime`** (both `raw_trips` and `clean_trips`)

**Why:** Most queries filter or sort by date (e.g., "show me trips from January 15"). Without an index, MongoDB performs a **collection scan** — reading all 3M documents. With a B-tree index on `pickup_datetime`, MongoDB jumps directly to matching records.

**Example query that benefits:**
```javascript
db.clean_trips.find({
  "pickup_datetime": { "$gte": ISODate("2023-01-15") }
}).sort({ "pickup_datetime": 1 })
```

**Result logged by the pipeline:**
```
Query time — before index: 0.4823s | after index: 0.0012s
```
