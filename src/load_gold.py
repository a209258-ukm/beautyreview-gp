"""Build and test the Gold star schema with dbt.

Run from the project root, after src/load_silver.py:  python src/load_gold.py
"""
from sqlalchemy import text

from db import get_engine
from run_dbt import dbt


def run():
    with open("sql/create_ai_tables.sql") as f:
        ddl = f.read()
    with get_engine().begin() as conn:
        conn.execute(text(ddl))
    dbt("build")          # loads the topic list, builds every Gold model, then runs every test


if __name__ == "__main__":
    run()
