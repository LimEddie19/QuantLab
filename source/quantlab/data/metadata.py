import sqlite3

from contextlib import contextmanager
from pathlib import Path
from collections.abc import Iterator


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
