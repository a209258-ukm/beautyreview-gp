"""Log in as each role and prove what it can and cannot do. Screenshot this for the report.

Run from the project root:  python tests/test_access_control.py
(after load_silver.py and apply_governance.py)
"""
import os
import sys

import psycopg2
from dotenv import load_dotenv

load_dotenv()
PROBE = "gold.access_probe"      # a temporary Gold table, created after the grants on purpose

CHECKS = [   # login, what is tested, SQL, should it work?
    ("dashboard_user", "read a Gold table", f"SELECT * FROM {PROBE}", True),
    ("dashboard_user", "change a Gold table", f"DELETE FROM {PROBE}", False),
    ("dashboard_user", "read Silver reviews", "SELECT comments FROM silver.reviews LIMIT 1", False),
    ("dashboard_user", "read Silver products", "SELECT * FROM silver.products LIMIT 1", False),
    ("dashboard_user", "create a table in Gold", "CREATE TABLE gold.not_allowed (id int)", False),
    ("engineer_user", "read Silver reviews", "SELECT comments FROM silver.reviews LIMIT 1", True),
    ("engineer_user", "update Silver", "UPDATE silver.reviews SET helpful_votes = helpful_votes "
                                       "WHERE review_key = (SELECT min(review_key) FROM silver.reviews)", True),
    ("engineer_user", "change a Gold table", f"INSERT INTO {PROBE} VALUES (2)", True),
    ("engineer_user", "create a new role", "CREATE ROLE not_allowed", False),
]
PASSWORDS = {"dashboard_user": "DASHBOARD_DB_PASSWORD", "engineer_user": "ENGINEER_DB_PASSWORD"}


def connect(user, password):
    return psycopg2.connect(host=os.getenv("PG_HOST", "localhost"), port=os.getenv("PG_PORT", "5432"),
                            dbname=os.getenv("PG_DB"), user=user, password=password)


def main():
    admin = connect(os.getenv("PG_USER"), os.getenv("PG_PASSWORD"))
    admin.autocommit = True
    admin.cursor().execute(f"DROP TABLE IF EXISTS {PROBE}; CREATE TABLE {PROBE} AS SELECT 1 AS id")
    failed = 0
    try:
        print(f"{'LOGIN':<16}{'ACTION':<26}{'EXPECTED':<10}{'ACTUAL':<10}RESULT")
        for login, action, query, allowed in CHECKS:
            conn = connect(login, os.getenv(PASSWORDS[login]))
            try:
                conn.cursor().execute(query)
                actual = True
            except psycopg2.errors.InsufficientPrivilege:
                actual = False
            finally:
                conn.rollback()          # never keep a change made by a test
                conn.close()
            ok = actual == allowed
            failed += not ok
            word = {True: "allowed", False: "denied"}
            print(f"{login:<16}{action:<26}{word[allowed]:<10}{word[actual]:<10}{'PASS' if ok else 'FAIL'}")
    finally:
        admin.cursor().execute(f"DROP TABLE IF EXISTS {PROBE}")
        admin.close()
    print(f"\n{len(CHECKS) - failed} of {len(CHECKS)} checks passed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
