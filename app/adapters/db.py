"""SQLite adapter: migrations, vote tallies, registry and guardian sessions."""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping, Sequence
from pathlib import Path

from app.adapters.obs.logger import Observability, get_observability
from app.adapters.obs.schema import ensure_error_log_schema

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS votes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invention_slug TEXT NOT NULL,
    alias TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (invention_slug, alias)
);
CREATE INDEX IF NOT EXISTS idx_votes_slug ON votes(invention_slug);

CREATE TABLE IF NOT EXISTS registry (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    alias TEXT NOT NULL,
    verdict TEXT NOT NULL CHECK (verdict IN ('human', 'machine', 'uncertain')),
    confidence REAL NOT NULL,
    at TEXT NOT NULL,
    request_id TEXT
);
CREATE INDEX IF NOT EXISTS idx_registry_at ON registry(at);

CREATE TABLE IF NOT EXISTS guardian_sessions (
    id TEXT PRIMARY KEY,
    payload TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_guardian_sessions_updated ON guardian_sessions(updated_at);
"""

INSERT_VOTE_SQL = (
    "INSERT OR IGNORE INTO votes (invention_slug, alias, created_at) VALUES (?, ?, ?)"
)
COUNT_VOTES_SQL = "SELECT COUNT(*) AS votes FROM votes WHERE invention_slug = ?"
TOP_VOTES_SQL = (
    "SELECT invention_slug, COUNT(*) AS votes FROM votes "
    "GROUP BY invention_slug ORDER BY votes DESC, invention_slug ASC LIMIT ?"
)
INSERT_REGISTRY_SQL = (
    "INSERT INTO registry (alias, verdict, confidence, at, request_id) "
    "VALUES (?, ?, ?, ?, ?)"
)
LIST_REGISTRY_SQL = (
    "SELECT alias, verdict, confidence, at FROM registry ORDER BY at DESC, id DESC LIMIT ?"
)
UPSERT_SESSION_SQL = """
INSERT INTO guardian_sessions (id, payload, status, created_at, updated_at)
VALUES (?, ?, ?, ?, ?)
ON CONFLICT(id) DO UPDATE SET
    payload = excluded.payload,
    status = excluded.status,
    updated_at = excluded.updated_at
"""
LOAD_SESSION_SQL = "SELECT payload FROM guardian_sessions WHERE id = ?"

SqlParams = Sequence[object] | Mapping[str, object]


class DatabaseError(RuntimeError):
    """Base class for database adapter failures."""


class DatabaseConnectionError(DatabaseError):
    """Raised when SQLite cannot be reached."""


class DatabaseQueryError(DatabaseError):
    """Raised when a SQL statement fails."""


class Database:
    """Small SQLite wrapper that reports every failure with redacted context."""

    def __init__(self, path: str | Path, obs: Observability | None = None) -> None:
        self.path = str(path)
        self._obs = obs or get_observability()
        if self.path != ":memory:":
            Path(self.path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._migrate()

    def _connect(self, operation: str) -> sqlite3.Connection:
        try:
            connection = sqlite3.connect(self.path, timeout=5.0, check_same_thread=False)
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("PRAGMA busy_timeout = 3000")
            return connection
        except sqlite3.Error as exc:
            self._obs.error(
                component="db",
                operation=operation,
                message=f"SQLite connection failed for {self.path}",
                exc=exc,
            )
            raise DatabaseConnectionError(f"cannot open SQLite database: {self.path}") from exc

    def _migrate(self) -> None:
        connection = self._connect("sqlite:migrate")
        try:
            connection.executescript(SCHEMA)
            ensure_error_log_schema(connection)
            connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute("PRAGMA synchronous = NORMAL")
            connection.commit()
        except sqlite3.Error as exc:
            connection.rollback()
            self._obs.critical(
                component="db",
                operation="sqlite:migrate",
                message="SQLite migration failed",
                exc=exc,
                sql=SCHEMA,
            )
            raise DatabaseQueryError("SQLite migration failed") from exc
        finally:
            connection.close()

    def execute(
        self,
        operation: str,
        sql: str,
        params: SqlParams = (),
    ) -> list[sqlite3.Row]:
        """Execute one statement, logging failures with the SQL and no values."""
        connection = self._connect(operation)
        try:
            cursor = connection.execute(sql, params)
            rows = cursor.fetchall()
            connection.commit()
            return rows
        except sqlite3.Error as exc:
            connection.rollback()
            self._report_query_error(operation, sql, params, exc)
            raise DatabaseQueryError(f"{operation} failed") from exc
        finally:
            connection.close()

    def record_vote(self, invention_slug: str, alias: str, at: str) -> int:
        """Insert an idempotent vote and return the new tally."""
        connection = self._connect("sqlite:insert_vote")
        sql = INSERT_VOTE_SQL
        try:
            connection.execute(sql, (invention_slug, alias, at))
            sql = COUNT_VOTES_SQL
            row = connection.execute(sql, (invention_slug,)).fetchone()
            connection.commit()
            return int(row["votes"]) if row is not None else 0
        except sqlite3.Error as exc:
            connection.rollback()
            self._report_query_error("sqlite:insert_vote", sql, (invention_slug, alias), exc)
            raise DatabaseQueryError("sqlite:insert_vote failed") from exc
        finally:
            connection.close()

    def vote_count(self, invention_slug: str) -> int:
        """Return the tally for one invention."""
        rows = self.execute("sqlite:count_votes", COUNT_VOTES_SQL, (invention_slug,))
        return int(rows[0]["votes"]) if rows else 0

    def top_voted(self, limit: int = 5) -> list[sqlite3.Row]:
        """Return the most voted inventions for the terminal registry screen."""
        return self.execute("sqlite:top_votes", TOP_VOTES_SQL, (limit,))

    def add_registry_entry(
        self,
        alias: str,
        verdict: str,
        confidence: float,
        at: str,
        request_id: str | None,
    ) -> None:
        """Append one guardian verdict to the registry."""
        self.execute(
            "sqlite:insert_registry",
            INSERT_REGISTRY_SQL,
            (alias, verdict, confidence, at, request_id),
        )

    def registry_entries(self, limit: int = 200) -> list[sqlite3.Row]:
        """Return the newest registry entries first."""
        return self.execute("sqlite:list_registry", LIST_REGISTRY_SQL, (limit,))

    def save_session(
        self,
        session_id: str,
        payload: str,
        status: str,
        created_at: str,
        updated_at: str,
    ) -> None:
        """Create or update one guardian session snapshot."""
        self.execute(
            "sqlite:upsert_session",
            UPSERT_SESSION_SQL,
            (session_id, payload, status, created_at, updated_at),
        )

    def load_session(self, session_id: str) -> str | None:
        """Return the stored session JSON, or None when unknown."""
        rows = self.execute("sqlite:load_session", LOAD_SESSION_SQL, (session_id,))
        return str(rows[0]["payload"]) if rows else None

    def purge_errors(self, days: int = 7) -> int:
        """Purge observability entries older than the retention window."""
        return self._obs.purge(days)

    def simulate_connection_failure(self) -> None:
        """Trigger a real SQLite connection error for the admin demo."""
        try:
            probe = sqlite3.connect("/proc/musee/interdit.db", timeout=0.1)
        except sqlite3.Error as exc:
            self._obs.error(
                component="db",
                operation="sqlite:connect",
                message="SQLite connection failure triggered by /admin/boom?kind=db",
                exc=exc,
            )
            raise DatabaseConnectionError("simulated SQLite connection failure") from exc
        probe.close()
        raise DatabaseConnectionError("simulation did not trigger a SQLite error")

    def simulate_query_failure(self) -> None:
        """Trigger a real SQLite query error for the admin demo."""
        self.execute("sqlite:admin_boom", "SELECT * FROM table_qui_nexiste_pas")

    def _report_query_error(
        self,
        operation: str,
        sql: str,
        params: SqlParams,
        exc: sqlite3.Error,
    ) -> None:
        self._obs.error(
            component="db",
            operation=operation,
            message=f"SQLite query failed during {operation}",
            exc=exc,
            sql=sql,
            context={"parameter_count": len(params)},
        )
