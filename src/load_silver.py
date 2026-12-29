"""Load the Silver Parquet files into PostgreSQL (schema: silver).

Run from the project root:  python src/load_silver.py

Emptying and refilling happen in one transaction: if anything fails, PostgreSQL
rolls back and the previous data is still there.
"""
import os

import pandas as pd
from sqlalchemy import text

from db import get_engine

SILVER = "data/lake/silver"
TABLES = ["products", "reviews", "product_barcodes"]      # products first: the others refer to it
OPTIONAL = {                                              # loaded once their script has been run
    "transform_obf.py": ["obf_products"],
    "transform_people.py": ["people", "interactions"],    # people first: interactions refer to it
}


def run():
    with open("sql/create_silver_tables.sql") as f:
        ddl = f.read()
    tables = list(TABLES)
    for script, names in OPTIONAL.items():
        if all(os.path.exists(f"{SILVER}/{name}.parquet") for name in names):
            tables += names
        else:
            print(f"NOTE: {', '.join(names)} not refreshed. Run src/{script} first.")
    with get_engine().begin() as conn:
        conn.execute(text(ddl))
        conn.execute(text("TRUNCATE " + ", ".join(f"silver.{t}" for t in tables)))
        for table in tables:
            df = pd.read_parquet(f"{SILVER}/{table}.parquet")
            df.to_sql(table, conn, schema="silver", if_exists="append", index=False,
                      method="multi", chunksize=1000)
            loaded = conn.execute(text(f"SELECT COUNT(*) FROM silver.{table}")).scalar()
            if loaded != len(df):
                raise RuntimeError(f"silver.{table}: loaded {loaded} of {len(df)} rows")
            print(f"silver.{table}: {loaded} rows")


if __name__ == "__main__":
    run()
