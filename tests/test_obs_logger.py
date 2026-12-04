from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from app.adapters.obs.logger import (
    Observability,
    get_request_id,
    set_request_id,
)


@pytest.fixture(autouse=True)
def reset_request_id() -> None:
    set_request_id("")
    yield
    set_request_id("")


def test_log_persists_structured_entry(tmp_path: Path) -> None:
    obs = Observability(tmp_path / "errors.db")

    obs.error(
        component="api",
        operation="GET /api/inventions/x",
        message="boom\non two lines",
        exc=ValueError("bad value"),
        request_id="req-1",
        client_kind="curl",
        http_status=500,
        sql="SELECT * FROM inventions WHERE slug = ?",
        duration_ms=12,
        context={"slug": "x", "count": 2},
    )

    entry = obs.get_entry(1)
    assert entry is not None
    assert entry["level"] == "ERROR"
    assert entry["component"] == "api"
    assert entry["operation"] == "GET /api/inventions/x"
    assert entry["message"] == "boom on two lines"
    assert entry["exc_type"] == "ValueError"
    assert entry["exc_message"] == "bad value"
    assert entry["request_id"] == "req-1"
    assert entry["client_kind"] == "curl"
    assert entry["http_status"] == 500
    assert entry["sql"] == "SELECT * FROM inventions WHERE slug = ?"
    assert entry["duration_ms"] == 12
    assert entry["context"] == '{"slug": "x", "count": 2}'
    assert len(entry["fingerprint"]) == 16


def test_log_uses_context_request_id_when_missing(tmp_path: Path) -> None:
    set_request_id("ctx-42")
    obs = Observability(tmp_path / "errors.db")

    obs.warning(component="db", operation="sqlite:test", message="careful")

    entry = obs.get_entry(1)
    assert entry is not None
    assert entry["request_id"] == "ctx-42"
    assert entry["client_kind"] == "internal"
    assert entry["level"] == "WARNING"


def test_log_redacts_configured_secrets(tmp_path: Path) -> None:
    obs = Observability(tmp_path / "errors.db", secrets=("super-secret",))

    obs.error(
        component="llm",
        operation="llm:test",
        message="token super-secret leaked",
        exc=RuntimeError("super-secret in exception"),
        context={"password": "super-secret", "note": "ok"},
    )

    entry = obs.get_entry(1)
    assert entry is not None
    assert "super-secret" not in entry["message"]
    assert "super-secret" not in entry["exc_message"]
    assert "super-secret" not in entry["stacktrace"]
    assert "super-secret" not in entry["context"]
    assert "[expurgé]" in entry["message"]


def test_log_redacts_token_and_key_patterns(tmp_path: Path) -> None:
    obs = Observability(tmp_path / "errors.db")

    obs.error(
        component="http",
        operation="POST /test",
        message="key sk-abcdefghijkl and password=hunter2",
        context={"authorization": "Bearer top-secret"},
    )

    entry = obs.get_entry(1)
    assert entry is not None
    assert "sk-abcdefghijkl" not in entry["message"]
    assert "hunter2" not in entry["message"]
    assert "top-secret" not in entry["context"]


def test_context_is_truncated_to_max_bytes(tmp_path: Path) -> None:
    obs = Observability(tmp_path / "errors.db")

    obs.error(
        component="http",
        operation="POST /test",
        message="large",
        context={"blob": "é" * 5000},
    )

    entry = obs.get_entry(1)
    assert entry is not None
    assert len(entry["context"].encode("utf-8")) <= 2048


def test_unserializable_context_is_marked(tmp_path: Path) -> None:
    obs = Observability(tmp_path / "errors.db")

    obs.error(
        component="http",
        operation="POST /test",
        message="bad context",
        context={object(): "value"},
    )

    entry = obs.get_entry(1)
    assert entry is not None
    assert entry["context"] == '{"unserializable": true}'


def test_query_groups_counts_occurrences(tmp_path: Path) -> None:
    obs = Observability(tmp_path / "errors.db")
    for _ in range(2):
        obs.error(
            component="db",
            operation="sqlite:test",
            message="same failure",
            exc=ValueError("same"),
        )

    groups = obs.query_groups(component="db")

    assert len(groups) == 1
    assert groups[0]["occurrences"] == 2
    assert groups[0]["component"] == "db"


def test_query_groups_filters_by_level_and_text(tmp_path: Path) -> None:
    obs = Observability(tmp_path / "errors.db")
    obs.warning(component="api", operation="GET /a", message="first needle")
    obs.error(component="db", operation="sqlite:b", message="second")

    assert [row["component"] for row in obs.query_groups(level="ERROR")] == ["db"]
    assert [row["component"] for row in obs.query_groups(text="needle")] == ["api"]


def test_query_request_and_occurrences(tmp_path: Path) -> None:
    obs = Observability(tmp_path / "errors.db")
    obs.warning(component="api", operation="GET /a", message="one", request_id="req-2")
    obs.error(component="db", operation="sqlite:b", message="two", request_id="req-2")
    obs.error(component="db", operation="sqlite:b", message="two", request_id="req-2")

    assert len(obs.query_request("req-2")) == 3
    fingerprint = obs.query_groups(component="db")[0]["fingerprint"]
    assert len(obs.query_occurrences(fingerprint)) == 2


def test_purge_removes_old_entries(tmp_path: Path) -> None:
    path = tmp_path / "errors.db"
    obs = Observability(path)
    obs.error(component="api", operation="GET /a", message="old")
    with sqlite3.connect(path) as connection:
        connection.execute("UPDATE error_log SET ts = '2000-01-01T00:00:00.000Z'")

    removed = obs.purge(days=1)

    assert removed == 1
    assert obs.query_groups() == []


def test_log_failure_is_swallowed(tmp_path: Path) -> None:
    obs = Observability(tmp_path)

    obs.error(component="api", operation="GET /a", message="cannot write")

    assert obs.query_groups() == []


def test_missing_entry_returns_none(tmp_path: Path) -> None:
    obs = Observability(tmp_path / "errors.db")

    assert obs.get_entry(999) is None


def test_request_id_context_helpers() -> None:
    assert get_request_id() == ""
    set_request_id("abc")
    assert get_request_id() == "abc"


def test_critical_level_and_time_filters(tmp_path: Path) -> None:
    obs = Observability(tmp_path / "errors.db")
    obs.critical(component="api", operation="GET /a", message="critical")

    assert [row["component"] for row in obs.query_groups(since="2000-01-01T00:00:00.000Z")] == [
        "api"
    ]
    assert [row["component"] for row in obs.query_groups(until="2999-01-01T00:00:00.000Z")] == [
        "api"
    ]
    assert obs.query_groups(since="2999-01-01T00:00:00.000Z") == []


def test_purge_failure_is_swallowed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    obs = Observability(tmp_path / "errors.db")

    def fail_connect(self: Observability) -> sqlite3.Connection:
        raise sqlite3.OperationalError("boom")

    monkeypatch.setattr(Observability, "_connect", fail_connect)

    assert obs.purge(days=1) == 0


def test_get_observability_creates_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import app.adapters.obs.logger as logger_module

    monkeypatch.setattr(logger_module, "_observability", None)
    monkeypatch.setenv("MUSEUM_DB_PATH", str(tmp_path / "default.db"))

    obs = logger_module.get_observability()

    assert isinstance(obs, Observability)
    assert logger_module.get_observability() is obs
