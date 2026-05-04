"""
dashboard.py — Streamlit web dashboard with 3 interactive charts.

Run this with:  uv run streamlit run app/dashboard.py

Each chart reads directly from MongoDB (no CSV exports).
Each chart answers a specific business question.
"""

import pandas as pd
import plotly.express as px
import streamlit as st

from app.config import AGG_LOCATIONS, AGG_MONTHLY, AGG_PAYMENTS
from app.database import get_db, ping

# --- Page setup ---
st.set_page_config(
    page_title="NYC Taxi Analytics",
    page_icon="🚕",
    layout="wide",
)

st.title("NYC Yellow Taxi Trip Analytics")
st.markdown(
    "**Dataset:** NYC TLC Yellow Taxi — January 2023 &nbsp;|&nbsp; "
    "**Platform:** MongoDB &nbsp;|&nbsp; "
    "**Pipeline:** Python + Pandas"
)
st.divider()

# --- Check MongoDB connection ---
if not ping():
    st.error(
        "Cannot connect to MongoDB. Make sure Docker is running: `docker compose up -d`"
    )
    st.stop()


# --- Data loaders (cached for 60 seconds so repeated clicks are fast) ---

@st.cache_data(ttl=60)
def load_monthly() -> pd.DataFrame:
    db = get_db()
    data = list(db[AGG_MONTHLY].find({}, {"_id": 0}))
    return pd.DataFrame(data)


@st.cache_data(ttl=60)
def load_locations() -> pd.DataFrame:
    db = get_db()
    data = list(db[AGG_LOCATIONS].find({}, {"_id": 0}))
    return pd.DataFrame(data)


@st.cache_data(ttl=60)
def load_payments() -> pd.DataFrame:
    db = get_db()
    data = list(db[AGG_PAYMENTS].find({}, {"_id": 0}))
    return pd.DataFrame(data)


# ---------------------------------------------------------------
# CHART 1: Monthly Revenue Trend (Line Chart)
# Business question: "How does taxi revenue vary over time?"
# ---------------------------------------------------------------
st.header("Chart 1 — Monthly Revenue Trend")
st.markdown("**Business Question:** How does total taxi revenue change month-over-month?")

df_monthly = load_monthly()

if df_monthly.empty:
    st.warning("No monthly revenue data found. Run the pipeline first.")
else:
    df_monthly = df_monthly.sort_values("month")

    # Summary metrics across the top
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Total Revenue", f"${df_monthly['total_revenue'].sum():,.0f}")
    col2.metric("Total Trips", f"{df_monthly['trip_count'].sum():,}")
    col3.metric("Avg Fare", f"${df_monthly['avg_fare'].mean():.2f}")
    col4.metric("Avg Duration", f"{df_monthly['avg_duration_minutes'].mean():.1f} min")

    fig1 = px.line(
        df_monthly,
        x="month",
        y="total_revenue",
        markers=True,
        title="Total Revenue by Month",
        labels={"month": "Month", "total_revenue": "Total Revenue ($)"},
        template="plotly_white",
    )
    fig1.update_traces(line_color="#f5a623", line_width=3, marker_size=8)
    fig1.update_layout(yaxis_tickprefix="$", yaxis_tickformat=",")
    st.plotly_chart(fig1, use_container_width=True)

    with st.expander("View raw monthly data"):
        st.dataframe(df_monthly, use_container_width=True)

st.divider()

# ---------------------------------------------------------------
# CHART 2: Top Pickup Locations (Horizontal Bar Chart)
# Business question: "Which pickup locations generate the most trips?"
# ---------------------------------------------------------------
st.header("Chart 2 — Top 20 Pickup Locations")
st.markdown(
    "**Business Question:** Which NYC pickup zones are busiest? "
    "(Location IDs map to NYC taxi zones — e.g. 132 = JFK Airport, 138 = LaGuardia)"
)

df_locations = load_locations()

if df_locations.empty:
    st.warning("No location data found. Run the pipeline first.")
else:
    # Filter control — let the user pick how many locations to show
    top_n = st.slider("Show top N locations", min_value=5, max_value=20, value=15, step=5)
    df_top = df_locations.sort_values("trip_count", ascending=False).head(top_n)
    df_top = df_top.sort_values("trip_count", ascending=True)   # Flip for horizontal bar

    df_top["location_label"] = "Zone " + df_top["location_id"].astype(str)

    fig2 = px.bar(
        df_top,
        x="trip_count",
        y="location_label",
        orientation="h",
        title=f"Top {top_n} Pickup Locations by Trip Count",
        labels={"trip_count": "Number of Trips", "location_label": "Pickup Zone"},
        color="trip_count",
        color_continuous_scale="YlOrRd",
        template="plotly_white",
    )
    fig2.update_layout(coloraxis_showscale=False)
    st.plotly_chart(fig2, use_container_width=True)

    with st.expander("View raw location data"):
        st.dataframe(df_locations, use_container_width=True)

st.divider()

# ---------------------------------------------------------------
# CHART 3: Payment Type Distribution (Pie Chart)
# Business question: "How are customers paying for trips?"
# ---------------------------------------------------------------
st.header("Chart 3 — Payment Type Distribution")
st.markdown(
    "**Business Question:** What proportion of customers pay by card vs cash? "
    "High cash usage can indicate fraud risk."
)

df_payments = load_payments()

if df_payments.empty:
    st.warning("No payment data found. Run the pipeline first.")
else:
    col_a, col_b = st.columns([2, 1])

    with col_a:
        fig3 = px.pie(
            df_payments,
            names="payment_type",
            values="trip_count",
            title="Trip Distribution by Payment Type",
            color_discrete_sequence=px.colors.qualitative.Set2,
            template="plotly_white",
        )
        fig3.update_traces(textposition="inside", textinfo="percent+label")
        st.plotly_chart(fig3, use_container_width=True)

    with col_b:
        st.markdown("**Payment Breakdown**")
        total_trips = df_payments["trip_count"].sum()
        for _, row in df_payments.iterrows():
            pct = row["trip_count"] / total_trips * 100
            st.metric(
                label=str(row["payment_type"]),
                value=f"{row['trip_count']:,} trips",
                delta=f"{pct:.1f}%",
            )

    with st.expander("View raw payment data"):
        st.dataframe(df_payments, use_container_width=True)

st.divider()
st.caption("Data source: NYC TLC | Platform: MongoDB | Built with Streamlit + Plotly")
