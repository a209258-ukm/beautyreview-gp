
import streamlit as st
import pandas as pd
import plotly.express as px
import os

from dotenv import load_dotenv
from sqlalchemy import create_engine, text

# Load environment variables
load_dotenv()

# Page configuration
st.set_page_config(
    page_title="Ulta Beauty Review Analytics",
    page_icon="💄",
    layout="wide"
)

# Dashboard title
st.title("💄 Ulta Beauty Review Analytics")
st.subheader("Customer Feedback & Product Complaint Analysis")

st.markdown("""
This dashboard helps Product Merchandising Managers,
Quality Assurance Teams and Customer Experience Strategists
understand negative customer feedback and recurring product concerns.
""")

st.divider()

# PostgreSQL connection
@st.cache_resource
def get_database_connection():
    user = os.getenv("PG_USER")
    password = os.getenv("PG_PASSWORD")
    host = os.getenv("PG_HOST", "localhost")
    port = os.getenv("PG_PORT", "5432")
    database = os.getenv("PG_DB")

    connection_url = (
        f"postgresql+psycopg2://{user}:{password}"
        f"@{host}:{port}/{database}"
    )

    return create_engine(connection_url)

# Check database connection
st.subheader("Database Connection")

try:
    engine = get_database_connection()

    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))

    st.success("Successfully connected to PostgreSQL!")

except Exception as error:
    st.error("Could not connect to PostgreSQL.")
    st.caption(str(error))

st.divider()

# Dashboard sections
st.subheader("Customer Feedback Overview")

col1, col2, col3 = st.columns(3)

col1.metric("Products Analysed", "Pending")
col2.metric("Negative Reviews", "Pending")
col3.metric("Complaint Categories", "Pending")

st.info(
    "Dashboard data will appear here once the Gold-layer "
    "tables have been created and populated."
)

st.subheader("Product Complaint Analysis")

st.write("**Products with the most negative feedback**")
st.empty()

st.write("**Most frequently reported product concerns**")
st.empty()

st.write("**Complaint category distribution**")
st.empty()

st.caption(
    "Data source: Gold-layer analytical tables | "
    "Ulta Beauty Group 40 Data Engineering Project"
)
