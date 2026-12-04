"""Shared SQLite schema for the observability error log."""

from __future__ import annotations

import sqlite3

ERROR_LOG_DDL = """
CREATE TABLE IF NOT EXISTS error_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    level TEXT NOT NULL,
    component TEXT NOT NULL,
    operation TEXT NOT NULL,
    message TEXT NOT NULL,
    exc_type TEXT,
    exc_message TEXT,
    stacktrace TEXT,
    request_id TEXT,
    client_kind TEXT,
    http_status INTEGER,
    sql TEXT,
    duration_ms INTEGER,
    context TEXT,
    fingerprint TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_error_log_ts ON error_log(ts);
CREATE INDEX IF NOT EXISTS idx_error_log_component ON error_log(component);
CREATE INDEX IF NOT EXISTS idx_error_log_level ON error_log(level);
CREATE INDEX IF NOT EXISTS idx_error_log_fingerprint ON error_log(fingerprint);
CREATE INDEX IF NOT EXISTS idx_error_log_request_id ON error_log(request_id);
"""


def ensure_error_log_schema(connection: sqlite3.Connection) -> None:
    """Create the error log table and indexes if they are missing."""
    connection.executescript(ERROR_LOG_DDL)
