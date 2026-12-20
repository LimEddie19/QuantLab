import sqlite3

from datetime import datetime, timezone
from contextlib import contextmanager
from pathlib import Path
from collections.abc import Iterator
from typing import Literal # Enum from c++

class MetadataStore:
    def __init__(
        self,
        db_path: str | Path = "data/metadata.db"
    ):
        self.db_path = Path(db_path)

        self.db_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        self._initialize_database()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.db_path)

        try:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")

            yield connection

            connection.commit()

        except Exception:
            connection.rollback()
            raise

        finally:
            connection.close()

    def _initialize_database(self) -> None:
        with self._connect() as connection:
            connection.execute("BEGIN")

            connection.execute("""
                CREATE TABLE IF NOT EXISTS datasets (
                    ticker TEXT PRIMARY KEY NOT NULL,
                    provider TEXT NOT NULL,
                    interval TEXT NOT NULL,
                    auto_adjust INTEGER NOT NULL
                        CHECK (auto_adjust IN (0, 1)),
                    first_date TEXT,
                    last_date TEXT,
                    row_count INTEGER NOT NULL DEFAULT 0
                        CHECK (row_count >= 0),
                    updated_at TEXT
                )
            """)

            connection.execute("""
                CREATE TABLE IF NOT EXISTS ingestion_runs (
                    id INTEGER PRIMARY KEY,
                    ticker TEXT NOT NULL,
                    requested_start TEXT NOT NULL,
                    requested_end TEXT NOT NULL,
                    started_at TEXT NOT NULL,
                    finished_at TEXT,
                    status TEXT NOT NULL
                        CHECK (
                            status IN (
                                'running',
                                'success',
                                'failed',
                                'cached'
                            )
                        ),
                    rows_downloaded INTEGER NOT NULL DEFAULT 0
                        CHECK (rows_downloaded >= 0),
                    error_message TEXT,

                    FOREIGN KEY (ticker)
                        REFERENCES datasets(ticker)
                )
            """)

    def register_dataset(
            self,
            ticker: str,
            provider: str,
            interval: str,
            auto_adjust: bool,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO datasets (
                    ticker,
                    provider,
                    interval,
                    auto_adjust
                )
                VALUES (?, ?, ?, ?)
                ON CONFLICT(ticker) DO NOTHING
                """,
                (
                    ticker,
                    provider,
                    interval,
                    int(auto_adjust),
                ),
            )

    def get_dataset(self, ticker: str) -> dict | None:
        with self._connect() as conn:
            conn.row_factory = sqlite3.Row

            row = conn.execute(
                """
                SELECT *
                FROM datasets
                WHERE ticker = ?
                """,
                (ticker,),
            ).fetchone()

            return dict(row) if row is not None else None

    def update_dataset(
            self,
            ticker: str,
            first_date: str,
            last_date: str,
            row_count: int,
    ) -> None:
        updated_at = datetime.now(timezone.utc).isoformat()

        with self._connect() as conn:
            cursor = conn.execute(
                """
                UPDATE datasets
                SET first_date = ?,
                    last_date = ?,
                    row_count = ?,
                    updated_at = ?
                WHERE ticker = ?
                """,
                (
                    first_date,
                    last_date,
                    row_count,
                    updated_at,
                    ticker,
                ),
            )

            if cursor.rowcount == 0:
                raise KeyError(
                    f"Dataset not registered: {ticker}"
                )

    def start_ingestion_run(
            self,
            ticker: str,
            requested_start: str,
            requested_end: str,
    ) -> int:
        started_at = datetime.now(timezone.utc).isoformat()

        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO ingestion_runs (
                    ticker,
                    requested_start,
                    requested_end,
                    started_at,
                    status,
                    rows_downloaded
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    ticker,
                    requested_start,
                    requested_end,
                    started_at,
                    "running",
                    0,
                ),
            )

            return cursor.lastrowid

    def finish_ingestion_run(
            self,
            run_id: int,
            status: Literal["success", "failed", "cached"], # Enumerators from c++
            rows_downloaded: int = 0,
            error_message: str | None = None,
    ) -> None:
        if status not in ("success", "failed", "cached"):
            raise ValueError(f"Invalid ingestion status: {status}")

        if rows_downloaded < 0:
            raise ValueError("rows_downloaded cannot be negative")

        if status == "failed" and not error_message:
            raise ValueError("Failed runs require an error message")

        if status != "failed" and error_message is not None:
            raise ValueError("Only failed runs can contain errors")

        if status == "cached" and rows_downloaded != 0:
            raise ValueError("Cached runs cannot download rows")

        finished_at = datetime.now(timezone.utc).isoformat()

        with self._connect() as conn:
            cursor = conn.execute(
                """
                UPDATE ingestion_runs
                SET finished_at = ?,
                    status = ?,
                    rows_downloaded = ?,
                    error_message = ?
                WHERE id = ?
                    AND status = 'running'
                """,
                (
                    finished_at,
                    status,
                    rows_downloaded,
                    error_message,
                    run_id,
                ),
            )

            if cursor.rowcount == 0:
                raise ValueError(
                    f"Ingestion run {run_id} does not exist "
                    "or has already finished"
                )

    def get_ingestion_runs(
            self,
            ticker: str,
    ) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT *
                FROM ingestion_runs
                WHERE ticker = ?
                ORDER BY started_at DESC, id DESC
                """,
                (ticker,),
            ).fetchall()

            return [dict(row) for row in rows]