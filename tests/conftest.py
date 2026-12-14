"""Test set-up: a real SQL Server, a scratch database, and the schema rebuilt before every test."""
import os
import re
import time
from pathlib import Path

import pymssql
import pytest

ROOT = Path(__file__).resolve().parent.parent
DATABASE = "sql_patterns_test"


def connect(database):
    return pymssql.connect(
        server=os.environ.get("MSSQL_HOST", "localhost"),
        port=int(os.environ.get("MSSQL_PORT", "1433")),
        user=os.environ.get("MSSQL_USER", "sa"),
        password=os.environ["MSSQL_SA_PASSWORD"],
        database=database,
        autocommit=True,          # the scripts open and close their own transactions
        login_timeout=5,
    )


@pytest.fixture(scope="session")
def server():
    """Waits for SQL Server to accept logins (a fresh container needs about 20 seconds), then
    makes the scratch database."""
    last = None
    for _ in range(60):
        try:
            conn = connect("master")
            break
        except pymssql.Error as error:
            last = error
            time.sleep(2)
    else:
        raise RuntimeError(f"SQL Server did not accept a login within two minutes: {last}")
    cursor = conn.cursor()
    cursor.execute(f"IF DB_ID('{DATABASE}') IS NULL CREATE DATABASE {DATABASE};")
    conn.close()


class Db:
    """A connection with the three things the tests do: run a script file, run a statement, ask a question."""

    def __init__(self, conn):
        self.conn = conn

    def run(self, path):
        """Runs a .sql file the way sqlcmd would (batches split on GO) and returns the rows of
        its last result set as dicts."""
        rows = []
        cursor = self.conn.cursor(as_dict=True)
        for batch in re.split(r"(?im)^\s*GO\s*;?\s*$", (ROOT / path).read_text(encoding="utf-8")):
            if batch.strip():
                cursor.execute(batch)
                if cursor.description:
                    rows = cursor.fetchall()
        return rows

    def execute(self, sql, params=None):
        cursor = self.conn.cursor()
        cursor.execute(sql, params)

    def query(self, sql, params=None):
        """-> the rows as tuples"""
        cursor = self.conn.cursor()
        cursor.execute(sql, params)
        return cursor.fetchall()

    def column(self, sql, params=None):
        """-> the first column of every row, as a list"""
        return [row[0] for row in self.query(sql, params)]

    # ---- test data. Ids are identity values, so each helper returns the id it made.

    def customer(self, email, name="Test Customer", referred_by=None):
        return self.query(
            "INSERT INTO dbo.Customer (Email, FullName, ReferredBy) OUTPUT inserted.CustomerId VALUES (%s, %s, %s)",
            (email, name, referred_by),
        )[0][0]

    def order(self, customer_id, status="NEW", total="10.00", placed="2026-06-01"):
        return self.query(
            "INSERT INTO dbo.CustomerOrder (CustomerId, StatusCode, Total, PlacedAt) OUTPUT inserted.OrderId VALUES (%s, %s, %s, %s)",
            (customer_id, status, total, placed),
        )[0][0]


@pytest.fixture
def db(server):
    """An empty copy of the schema. Every test starts from the same place and none can affect another."""
    conn = connect(DATABASE)
    database = Db(conn)
    database.execute("DROP TABLE IF EXISTS dbo.CustomerOrder; DROP TABLE IF EXISTS dbo.Customer; DROP TABLE IF EXISTS dbo.OrderStatus;")
    database.run("schema/schema.sql")
    yield database
    conn.close()


@pytest.fixture
def shop(db):
    """The schema with its reference data loaded by the seed script."""
    db.run("patterns/01_rerunnable_seed.sql")
    return db
