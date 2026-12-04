import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path, timeout=5)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self) -> None:
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS tasks (
                    id TEXT PRIMARY KEY,
                    repository_url TEXT NOT NULL,
                    prompt TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (status IN (
                        'created', 'fetching_repository', 'analyzing', 'developing',
                        'reviewing', 'revision', 'completed',
                        'completed_with_warnings', 'failed'
                    )),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    analysis_result TEXT,
                    development_result TEXT,
                    review_result TEXT,
                    error TEXT
                )
                """
            )
            columns = {row["name"] for row in connection.execute("PRAGMA table_info(tasks)")}
            if "agents" not in columns:
                connection.execute("""ALTER TABLE tasks ADD COLUMN agents TEXT NOT NULL
                    DEFAULT '["analyst","developer","reviewer"]'""")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS task_agent_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
                    agent TEXT NOT NULL CHECK (agent IN ('analyst', 'developer', 'reviewer')),
                    iteration INTEGER NOT NULL CHECK (iteration >= 0),
                    result TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )

    def check(self) -> None:
        with self.connect() as connection:
            connection.execute("SELECT 1").fetchone()
