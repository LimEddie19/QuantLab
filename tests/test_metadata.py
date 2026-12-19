import sqlite3

import pytest

from quantlab.data.metadata import MetadataStore

def test_database_creation(tmp_path):
    db_path = tmp_path / "metadata.db"

    MetadataStore(db_path)

    assert db_path.exists()
    assert db_path.is_file()

def test_database_creates_parent_directory(tmp_path):
    db_path = tmp_path / "data" / "metadata.db"

    MetadataStore(db_path)

    assert db_path.exists()

def test_database_tables_exist(tmp_path):
    store = MetadataStore(tmp_path / "metadata.db")

    with store._connect() as connection:
        rows = connection.execute("""
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
        """).fetchall()

    tables = {row["name"] for row in rows}

    assert "datasets" in tables
    assert "ingestion_runs" in tables

def test_database_initialization_is_idempotent(tmp_path):
    db_path = tmp_path / "metadata.db"

    store = MetadataStore(db_path)

    with store._connect() as connection:
        connection.execute("""
            INSERT INTO datasets (
                ticker, provider, interval, auto_adjust
            )
            VALUES (?, ?, ?, ?)
        """, ("NVDA", "Yahoo Finance", "1d", 1))

    reopened = MetadataStore(db_path)

    with reopened._connect() as connection:
        row = connection.execute("""
            SELECT ticker
            FROM datasets
            WHERE ticker = ?
        """, ("NVDA",)).fetchone()

    assert row is not None
    assert row["ticker"] == "NVDA"

def test_foreign_key_enforcement(tmp_path):
    store = MetadataStore(tmp_path / "metadata.db")

    with pytest.raises(sqlite3.IntegrityError):
        with store._connect() as connection:
            connection.execute("""
                INSERT INTO ingestion_runs (
                    ticker,
                    requested_start,
                    requested_end,
                    started_at,
                    status
                )
                VALUES (?, ?, ?, ?, ?)
            """, (
                "NVDA",
                "2025-01-01",
                "2025-01-31",
                "2025-02-01T00:00:00+00:00",
                "running"
            ))

def test_transaction_rollback(tmp_path):
    store = MetadataStore(tmp_path / "metadata.db")

    with pytest.raises(RuntimeError):
        with store._connect() as connection:
            connection.execute("""
                INSERT INTO datasets (
                    ticker, provider, interval, auto_adjust
                )
                VALUES (?, ?, ?, ?)
            """, ("NVDA", "Yahoo Finance", "1d", 1))

            raise RuntimeError("Simulated failure")

    with store._connect() as connection:
        row = connection.execute("""
            SELECT COUNT(*) AS count
            FROM datasets
        """).fetchone()

    assert row["count"] == 0

def test_negative_row_count_rejected(tmp_path):
    store = MetadataStore(tmp_path / "metadata.db")

    with pytest.raises(sqlite3.IntegrityError):
        with store._connect() as connection:
            connection.execute("""
                INSERT INTO datasets (
                    ticker,
                    provider,
                    interval,
                    auto_adjust,
                    row_count
                )
                VALUES (?, ?, ?, ?, ?)
            """, ("NVDA", "Yahoo Finance", "1d", 1, -1))