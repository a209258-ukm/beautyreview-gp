
import os

import streamlit as st
import pandas as pd
import plotly.express as px

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL


# ==========================================
# 1. ENVIRONMENT CONFIGURATION
# ==========================================

load_dotenv()

st.set_page_config(
    page_title="Ulta Beauty Review Analytics",
    page_icon="💄",
    layout="wide"
)


# ==========================================
# 2. DASHBOARD HEADER
# ==========================================

st.title("💄 Ulta Beauty Review Analytics")

st.subheader("Customer Feedback & Product Complaint Analysis")

st.markdown("""
This dashboard helps Product Merchandising Managers, Quality Assurance
Teams and Customer Experience Strategists understand negative customer
feedback and recurring product concerns.

The analysis highlights products receiving negative reviews and
the most frequently reported customer complaints.
""")

st.divider()


# ==========================================
# 3. DATABASE CONNECTION
# ==========================================

@st.cache_resource
def get_database_connection():

    user = "beauty_analyst"
    password = os.getenv("DASHBOARD_DB_PASSWORD")

    host = os.getenv("PG_HOST", "localhost")
    port = int(os.getenv("PG_PORT", "5432"))
    database = os.getenv("PG_DB", "beautyreview")

    if not password:
        raise ValueError(
            "DASHBOARD_DB_PASSWORD is missing from .env"
        )

    connection_url = URL.create(
        drivername="postgresql+psycopg2",
        username=user,
        password=password,
        host=host,
        port=port,
        database=database
    )

    return create_engine(
        connection_url,
        pool_pre_ping=True
    )


# ==========================================
# 4. LOAD GOLD-LAYER DATA
# ==========================================

@st.cache_data(ttl=300)
def load_dashboard_data():

    engine = get_database_connection()

    negative_reviews_query = """
        SELECT
            product_id,
            product_name,
            brand,
            category,
            price_usd,
            total_reviews,
            negative_reviews,
            negative_pct,
            avg_rating,
            has_enough_reviews
        FROM gold.mart_product_negative_reviews
        ORDER BY negative_pct DESC
    """

    product_complaints_query = """
        SELECT
            product_id,
            product_name,
            brand,
            category,
            topic_code,
            topic_name,
            complaint_reviews
        FROM gold.mart_product_complaints
        ORDER BY complaint_reviews DESC
    """

    complaint_topics_query = """
        SELECT
            topic_code,
            topic_name,
            complaint_reviews,
            products_affected
        FROM gold.mart_complaint_topics
        ORDER BY complaint_reviews DESC
    """

    with engine.connect() as connection:

        negative_reviews = pd.read_sql(
            text(negative_reviews_query),
            connection
        )

        product_complaints = pd.read_sql(
            text(product_complaints_query),
            connection
        )

        complaint_topics = pd.read_sql(
            text(complaint_topics_query),
            connection
        )

    return (
        negative_reviews,
        product_complaints,
        complaint_topics
    )


# ==========================================
# 5. CONNECT AND LOAD DATA
# ==========================================

try:

    negative, complaints, topics = load_dashboard_data()

    st.success(
        "Successfully connected to PostgreSQL Gold-layer tables!"
    )

except Exception as error:

    st.error("Unable to connect to the Gold-layer database.")

    st.exception(error)

    st.stop()


# ==========================================
# 6. CUSTOMER FEEDBACK OVERVIEW
# ==========================================

st.subheader("📊 Customer Feedback Overview")

eligible = negative[
    negative["has_enough_reviews"].fillna(False).astype(bool)
].copy()

col1, col2, col3 = st.columns(3)

total_products = negative["product_id"].nunique()

total_negative_reviews = int(
    negative["negative_reviews"].fillna(0).sum()
)

total_complaint_categories = topics["topic_code"].nunique()

col1.metric(
    "Products Analysed",
    f"{total_products:,}"
)

col2.metric(
    "Negative Reviews",
    f"{total_negative_reviews:,}"
)

col3.metric(
    "Complaint Categories",
    f"{total_complaint_categories:,}"
)

st.divider()


# ==========================================
# 7. PRODUCTS WITH MOST NEGATIVE FEEDBACK
# ==========================================

st.subheader("🔎 Products with the Most Negative Feedback")

st.caption(
    "Products are ranked by the percentage of negative reviews. "
    "Only products meeting the minimum review requirement are included."
)

if not eligible.empty:

    top_negative_products = (
        eligible
        .sort_values("negative_pct", ascending=False)
        .head(10)
        .sort_values("negative_pct", ascending=True)
    )

    fig1 = px.bar(
        top_negative_products,
        x="negative_pct",
        y="product_name",
        orientation="h",
        color="negative_pct",
        color_continuous_scale="Reds",
        text="negative_pct",
        labels={
            "negative_pct": "Negative Reviews (%)",
            "product_name": "Product"
        },
        title="Top 10 Products by Negative Review Percentage"
    )

    fig1.update_traces(
        texttemplate="%{text:.1f}%",
        textposition="outside"
    )

    fig1.update_layout(
        xaxis_title="Negative Reviews (%)",
        yaxis_title="Product",
        coloraxis_showscale=False
    )

    st.plotly_chart(
        fig1,
        use_container_width=True
    )

    st.markdown("**Product Review Details**")

    st.dataframe(
        eligible[
            [
                "product_name",
                "brand",
                "category",
                "total_reviews",
                "negative_reviews",
                "negative_pct",
                "avg_rating"
            ]
        ].sort_values(
            "negative_pct",
            ascending=False
        ),
        use_container_width=True,
        hide_index=True
    )

else:

    st.info("No eligible product review records are available.")


st.divider()


# ==========================================
# 8. MOST FREQUENT CUSTOMER COMPLAINTS
# ==========================================

st.subheader("⚠️ Most Frequently Reported Product Concerns")

if not topics.empty:

    topic_chart_data = topics.sort_values(
        "complaint_reviews",
        ascending=True
    )

    fig2 = px.bar(
        topic_chart_data,
        x="complaint_reviews",
        y="topic_name",
        orientation="h",
        color="complaint_reviews",
        color_continuous_scale="Oranges",
        text="complaint_reviews",
        labels={
            "complaint_reviews": "Complaint Reviews",
            "topic_name": "Complaint Category"
        },
        title="Customer Complaint Category Distribution"
    )

    fig2.update_layout(
        xaxis_title="Number of Complaint Reviews",
        yaxis_title="Complaint Category",
        coloraxis_showscale=False
    )

    st.plotly_chart(
        fig2,
        use_container_width=True
    )

    st.markdown("**Complaint Category Summary**")

    st.dataframe(
        topics,
        use_container_width=True,
        hide_index=True
    )

else:

    st.info("No complaint topic records are available.")


st.divider()


# ==========================================
# 9. PRODUCT COMPLAINT ANALYSIS
# ==========================================

st.subheader("💬 Product Complaint Details")

if not complaints.empty:

    top_complaints = (
        complaints
        .sort_values(
            "complaint_reviews",
            ascending=False
        )
        .head(10)
        .sort_values(
            "complaint_reviews",
            ascending=True
        )
    )

    fig3 = px.bar(
        top_complaints,
        x="complaint_reviews",
        y="product_name",
        color="topic_name",
        orientation="h",
        labels={
            "complaint_reviews": "Complaint Reviews",
            "product_name": "Product",
            "topic_name": "Complaint Category"
        },
        title="Top 10 Product and Complaint Combinations"
    )

    fig3.update_layout(
        xaxis_title="Number of Complaint Reviews",
        yaxis_title="Product"
    )

    st.plotly_chart(
        fig3,
        use_container_width=True
    )

    st.markdown("**Detailed Product Complaints**")

    st.dataframe(
        complaints,
        use_container_width=True,
        hide_index=True
    )

else:

    st.info("No product complaint records are available.")


# ==========================================
# 10. FOOTER
# ==========================================

st.divider()

st.caption(
    "Data source: Gold-layer analytical tables | "
    "Ulta Beauty Group 40 Data Engineering Project"
)

st.caption(
    "Powered by Streamlit, PostgreSQL, Python and Plotly."
)
