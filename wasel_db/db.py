"""db.py : the ONE place where our Python code talks to PostgreSQL.

WHAT IS IT FOR?
Later, the chatbot tools (get_order, cancel_order, ...) will need to ask the
database things. Instead of every tool opening its own connection in its own
way, they all use the small helpers in this file.

WHERE DOES IT RUN?
On your computer, in Python (inside a virtual environment).
The database itself runs in the Docker container. This file is the "phone"
that calls it.

HOW TO RUN / TEST IT?
    1. docker compose up -d                 (start the database first)
    2. pip install -r requirements.txt      (once)
    3. python db.py                         (prints a quick health check)
"""
import os
from contextlib import contextmanager

import psycopg                      # the library that speaks to PostgreSQL
from psycopg.rows import dict_row   # so each row comes back as a dictionary
from dotenv import load_dotenv      # reads the ".env" file for us

# Read the ".env" file and put its lines into the program's environment.
load_dotenv()

# The address of the database: postgresql://USER:PASSWORD@HOST:PORT/DATABASE
# We read it from the environment so no password is written inside the code.
# The text after the comma is only a fallback for local testing.
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://wasel:change_me@localhost:5432/wasel")


@contextmanager
def get_conn():
    """Open a connection, give it to you, then close it for you.

    Use it with "with":
        with get_conn() as conn:
            ...
    When the "with" block ends WITHOUT an error, your changes are SAVED (commit).
    If an error happens inside, everything is UNDONE (rollback), so the
    database is never left half-changed. This matters for cancel_order.
    """
    # row_factory=dict_row means a row looks like {"order_id": 1003, "status": "confirmed"}
    # instead of a plain tuple (1003, "confirmed"). Much easier to read.
    with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
        yield conn


def fetch_one(sql: str, params: tuple = ()):
    """Run a SELECT and return the FIRST row (a dict), or None if nothing matched."""
    with get_conn() as conn:
        return conn.execute(sql, params).fetchone()


def fetch_all(sql: str, params: tuple = ()):
    """Run a SELECT and return ALL rows as a list of dicts (empty list if none)."""
    with get_conn() as conn:
        return conn.execute(sql, params).fetchall()


def execute(sql: str, params: tuple = ()):
    """Run an INSERT / UPDATE / DELETE and return the first row it gives back, if any.

    If your SQL ends with  RETURNING ...  you get that row back as a dict.
    The change is saved when this function ends.
    """
    with get_conn() as conn:
        cur = conn.execute(sql, params)
        return cur.fetchone() if cur.description else None


# ---------------------------------------------------------------------------
# SAFETY NOTE (very important): always pass values through "params"
# and put %s in the SQL where each value goes. Like this:
#
#     fetch_one("SELECT * FROM orders WHERE order_id = %s", (order_id,))
#
# NEVER glue user text into the SQL string yourself (f"... {order_id}").
# A bad user could type SQL commands and wreck the database (SQL injection).
# With %s, psycopg sends the value separately, so it is always treated as
# plain data, never as a command.
# ---------------------------------------------------------------------------


if __name__ == "__main__":
    # A quick health check. Run it with:  python db.py
    print("Connecting to:", DATABASE_URL.split("@")[-1])  # hide the password
    for table in ("users", "orders", "status_history", "photo_checks"):
        row = fetch_one(f"SELECT count(*) AS n FROM {table}")  # table names are ours, not user input
        print(f"  {table}: {row['n']} rows")

    print("\nOrder 1003:")
    print(" ", fetch_one("SELECT order_id, sender_id, status, confirmed_at FROM orders WHERE order_id = %s", (1003,)))
