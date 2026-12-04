"""Structured SQLite error log with redaction, fingerprinting and retention."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import sqlite3
import threading
import traceback
from collections.abc import Mapping, Sequence
from contextvars import ContextVar
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal

from app.adapters.obs.schema import ensure_error_log_schema

Level = Literal["WARNING", "ERROR", "CRITICAL"]
Component = Literal["http", "api", "terminal", "mcp", "domain", "db", "llm"]
ClientKind = Literal["curl", "browser", "mcp", "internal"]

CONTEXT_MAX_BYTES = 2048
VISITOR_ANSWER_MAX = 120
RETENTION_DAYS = 7
SQL_MAX_CHARS = 2048

_TOKEN_PATTERN = re.compile(r"sk-[A-Za-z0-9_-]{8,}")
_SECRET_KEY_PATTERN = re.compile(
    r'(?i)("?(?:authorization|api[_-]?key|password|secret)"?\s*[:=]\s*)'
    r'("[^"]*"|[^\s,;}]+)'
)

_INSERT_SQL = """
INSERT INTO error_log (
    ts, level, component, operation, message, exc_type, exc_message, stacktrace,
    request_id, client_kind, http_status, sql, duration_ms, context, fingerprint
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
"""

_request_id: ContextVar[str] = ContextVar("request_id", default="")
_stderr = logging.getLogger("museum.obs")


def set_request_id(value: str) -> None:
    """Attach a correlation id to the current request context."""
    _request_id.set(value)


def get_request_id() -> str:
    """Return the correlation id of the current request, if any."""
    return _request_id.get()


def utc_now() -> str:
    """Return the current UTC timestamp with millisecond precision."""
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class Observability:
    """Write and query the error_log table without ever crashing the app."""

    def __init__(self, db_path: str | Path, secrets: Sequence[str] = ()) -> None:
        self._db_path = str(db_path)
        self._secrets = tuple(secret for secret in secrets if len(secret) >= 4)
        self._lock = threading.Lock()
        self._schema_ready = False

    def log(
        self,
        *,
        level: Level,
        component: Component,
        operation: str,
        message: str,
        exc: BaseException | None = None,
        request_id: str | None = None,
        client_kind: ClientKind = "internal",
        http_status: int | None = None,
        sql: str | None = None,
        duration_ms: int | None = None,
        context: Mapping[str, object] | None = None,
    ) -> None:
        """Persist one structured entry; failures only reach stderr."""
        try:
            self._ensure_schema()
            values = self._build_values(
                level=level,
                component=component,
                operation=operation,
                message=message,
                exc=exc,
                request_id=request_id,
                client_kind=client_kind,
                http_status=http_status,
                sql=sql,
                duration_ms=duration_ms,
                context=context,
            )
            connection = self._connect()
            try:
                connection.execute(_INSERT_SQL, values)
                connection.commit()
            finally:
                connection.close()
        except (sqlite3.Error, OSError, TypeError, ValueError) as failure:
            _stderr.error("observability write failed: %s", failure)

    def warning(self, **kwargs: object) -> None:
        """Log a WARNING entry."""
        self.log(level="WARNING", **kwargs)  # type: ignore[arg-type]

    def error(self, **kwargs: object) -> None:
        """Log an ERROR entry."""
        self.log(level="ERROR", **kwargs)  # type: ignore[arg-type]

    def critical(self, **kwargs: object) -> None:
        """Log a CRITICAL entry."""
        self.log(level="CRITICAL", **kwargs)  # type: ignore[arg-type]

    def purge(self, days: int = RETENTION_DAYS) -> int:
        """Delete entries older than the retention window."""
        cutoff = (datetime.now(UTC) - timedelta(days=days)).isoformat(
            timespec="milliseconds"
        ).replace("+00:00", "Z")
        try:
            self._ensure_schema()
            connection = self._connect()
            try:
                cursor = connection.execute("DELETE FROM error_log WHERE ts < ?", (cutoff,))
                connection.commit()
                return cursor.rowcount
            finally:
                connection.close()
        except (sqlite3.Error, OSError) as failure:
            _stderr.error("observability purge failed: %s", failure)
            return 0

    def query_groups(
        self,
        *,
        component: str | None = None,
        level: str | None = None,
        since: str | None = None,
        until: str | None = None,
        text: str | None = None,
        limit: int = 200,
    ) -> list[sqlite3.Row]:
        """Return occurrences grouped by fingerprint, newest group first."""
        clause, params = self._filters(component, level, since, until, text)
        sql = (
            "SELECT fingerprint, COUNT(*) AS occurrences, MIN(ts) AS first_seen, "
            "MAX(ts) AS last_seen, component, level, message "
            f"FROM error_log {clause} GROUP BY fingerprint "
            "ORDER BY last_seen DESC LIMIT ?"
        )
        return self._query(sql, (*params, limit))

    def query_occurrences(self, fingerprint: str, limit: int = 200) -> list[sqlite3.Row]:
        """Return individual occurrences for one fingerprint."""
        return self._query(
            "SELECT * FROM error_log WHERE fingerprint = ? ORDER BY ts DESC LIMIT ?",
            (fingerprint, limit),
        )

    def query_request(self, request_id: str) -> list[sqlite3.Row]:
        """Return every entry sharing a correlation id."""
        return self._query(
            "SELECT * FROM error_log WHERE request_id = ? ORDER BY ts ASC",
            (request_id,),
        )

    def get_entry(self, entry_id: int) -> sqlite3.Row | None:
        """Return one detailed entry by primary key."""
        rows = self._query("SELECT * FROM error_log WHERE id = ?", (entry_id,))
        return rows[0] if rows else None

    def _filters(
        self,
        component: str | None,
        level: str | None,
        since: str | None,
        until: str | None,
        text: str | None,
    ) -> tuple[str, list[object]]:
        conditions: list[str] = []
        params: list[object] = []
        if component:
            conditions.append("component = ?")
            params.append(component)
        if level:
            conditions.append("level = ?")
            params.append(level)
        if since:
            conditions.append("ts >= ?")
            params.append(since)
        if until:
            conditions.append("ts <= ?")
            params.append(until)
        if text:
            conditions.append(
                "(message LIKE ? OR operation LIKE ? OR context LIKE ? OR exc_message LIKE ?)"
            )
            needle = f"%{text}%"
            params.extend((needle, needle, needle, needle))
        clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        return clause, params

    def _build_values(
        self,
        *,
        level: Level,
        component: Component,
        operation: str,
        message: str,
        exc: BaseException | None,
        request_id: str | None,
        client_kind: ClientKind,
        http_status: int | None,
        sql: str | None,
        duration_ms: int | None,
        context: Mapping[str, object] | None,
    ) -> tuple[object, ...]:
        clean_message = self._one_line(message)
        exc_type = type(exc).__name__ if exc is not None else None
        exc_message = self._one_line(str(exc)) if exc is not None else None
        stacktrace = self._format_traceback(exc)
        clean_sql = self._redact(sql)[:SQL_MAX_CHARS] if sql else None
        return (
            utc_now(),
            level,
            component,
            operation,
            clean_message,
            exc_type,
            exc_message,
            stacktrace,
            request_id if request_id is not None else get_request_id(),
            client_kind,
            http_status,
            clean_sql,
            duration_ms,
            self._context_json(context),
            self._fingerprint(exc, component, operation, clean_message),
        )

    def _fingerprint(
        self,
        exc: BaseException | None,
        component: Component,
        operation: str,
        message: str,
    ) -> str:
        if exc is None:
            basis = f"{component}|{operation}|{message}"
        else:
            frames = traceback.extract_tb(exc.__traceback__)
            top = frames[-1] if frames else None
            location = f"{Path(top.filename).name}:{top.name}" if top else "unknown"
            basis = f"{type(exc).__name__}|{location}|{operation}"
        return hashlib.sha256(basis.encode("utf-8")).hexdigest()[:16]

    def _format_traceback(self, exc: BaseException | None) -> str | None:
        if exc is None:
            return None
        formatted = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        return self._redact(formatted)

    def _context_json(self, context: Mapping[str, object] | None) -> str | None:
        if context is None:
            return None
        try:
            payload = json.dumps(context, ensure_ascii=False, default=str)
        except (TypeError, ValueError):
            payload = json.dumps({"unserializable": True})
        payload = self._redact(payload)
        encoded = payload.encode("utf-8")[:CONTEXT_MAX_BYTES]
        return encoded.decode("utf-8", errors="ignore")

    def _one_line(self, text: str) -> str:
        return self._redact(" ".join(text.split()))

    def _redact(self, text: str | None) -> str:
        if text is None:
            return ""
        result = text
        for secret in self._secrets:
            result = result.replace(secret, "[expurgé]")
        result = _TOKEN_PATTERN.sub("[expurgé]", result)
        result = _SECRET_KEY_PATTERN.sub(r"\1[expurgé]", result)
        return result

    def _ensure_schema(self) -> None:
        if self._schema_ready:
            return
        with self._lock:
            if self._schema_ready:
                return
            connection = self._connect()
            try:
                ensure_error_log_schema(connection)
                connection.commit()
                self._schema_ready = True
            finally:
                connection.close()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self._db_path, timeout=3.0, check_same_thread=False)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 3000")
        return connection

    def _query(self, sql: str, params: Sequence[object]) -> list[sqlite3.Row]:
        try:
            self._ensure_schema()
            connection = self._connect()
            try:
                return list(connection.execute(sql, params).fetchall())
            finally:
                connection.close()
        except (sqlite3.Error, OSError) as failure:
            _stderr.error("observability query failed: %s", failure)
            return []


_observability: Observability | None = None
_observability_lock = threading.Lock()


def configure_observability(db_path: str | Path, secrets: Sequence[str] = ()) -> Observability:
    """Install the process-wide observability sink."""
    global _observability
    with _observability_lock:
        _observability = Observability(db_path, secrets=secrets)
        return _observability


def get_observability() -> Observability:
    """Return the configured sink, creating a default one on first use."""
    global _observability
    if _observability is None:
        with _observability_lock:
            if _observability is None:
                path = os.environ.get("MUSEUM_DB_PATH", "museum.db")
                _observability = Observability(path)
    return _observability
