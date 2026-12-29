"""Create the roles in sql/governance.sql and one login for each of them.

Run from the project root:  python src/apply_governance.py
Passwords come from .env, so they are never stored in GitHub.
"""
import os

from dotenv import load_dotenv
from psycopg2 import sql

from db import get_engine

load_dotenv()
LOGINS = {   # login name: (group role, password variable in .env)
    "engineer_user": ("beauty_engineer", "ENGINEER_DB_PASSWORD"),
    "dashboard_user": ("beauty_analyst", "DASHBOARD_DB_PASSWORD"),
}


def run():
    missing = [var for _, var in LOGINS.values() if not os.getenv(var)]
    if missing:
        raise RuntimeError(f"Add these to your .env file first: {', '.join(missing)}")

    conn = get_engine().raw_connection()
    try:
        cur = conn.cursor()
        with open("sql/governance.sql") as f:
            cur.execute(f.read())
        for login, (role, var) in LOGINS.items():
            cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (login,))
            action = "ALTER" if cur.fetchone() else "CREATE"
            cur.execute(sql.SQL(action + " ROLE {} LOGIN PASSWORD {}").format(
                sql.Identifier(login), sql.Literal(os.environ[var])))
            cur.execute(sql.SQL("GRANT {} TO {}").format(sql.Identifier(role), sql.Identifier(login)))
            print(f"{login} -> {role}")
        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    run()
