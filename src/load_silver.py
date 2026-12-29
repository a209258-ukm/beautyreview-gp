"""Load the Silver Parquet files into PostgreSQL (schema: silver).

Run from the project root:  python src/load_silver.py

Emptying and refilling happen in one transaction: if anything fails, PostgreSQL
rolls back and the previous data is still there.
"""
import pandas as pd
from sqlalchemy import text

from db import get_engine

SILVER = "data/lake/silver"
TABLES = ["products", "reviews", "product_barcodes"]      # products first: the others refer to it


def run():
    with open("sql/create_silver_tables.sql") as f:
        ddl = f.read()
    with get_engine().begin() as conn:
        conn.execute(text(ddl))
        conn.execute(text("TRUNCATE " + ", ".join(f"silver.{t}" for t in TABLES)))
        for table in TABLES:
            df = pd.read_parquet(f"{SILVER}/{table}.parquet")
            df.to_sql(table, conn, schema="silver", if_exists="append", index=False,
                      method="multi", chunksize=1000)
            loaded = conn.execute(text(f"SELECT COUNT(*) FROM silver.{table}")).scalar()
            if loaded != len(df):
                raise RuntimeError(f"silver.{table}: loaded {loaded} of {len(df)} rows")
            print(f"silver.{table}: {loaded} rows")


if __name__ == "__main__":
    run()
