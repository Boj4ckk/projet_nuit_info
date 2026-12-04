from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from app.adapters.db import (
    Database,
    DatabaseConnectionError,
    DatabaseQueryError,
)
from app.adapters.obs.logger import Observability

AT = "2026-12-04T01:00:00.000Z"
AT_LATER = "2026-12-04T01:01:00.000Z"


@pytest.fixture
def obs(tmp_path: Path) -> Observability:
    return Observability(tmp_path / "museum.db", secrets=("super-secret-value",))


@pytest.fixture
def db(tmp_path: Path, obs: Observability) -> Database:
    return Database(tmp_path / "museum.db", obs=obs)


def test_migrations_create_tables(db: Database) -> None:
    connection = sqlite3.connect(db.path)
    try:
        names = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
    finally:
        connection.close()
    assert {"votes", "registry", "guardian_sessions", "error_log"} <= names


def test_votes_are_idempotent_per_alias(db: Database) -> None:
    assert db.record_vote("crispr-cas9", "alice", AT) == 1
    assert db.record_vote("crispr-cas9", "alice", AT_LATER) == 1
    assert db.record_vote("crispr-cas9", "bob", AT) == 2
    assert db.record_vote("transformers", "alice", AT) == 1
    assert db.vote_count("crispr-cas9") == 2
    assert db.vote_count("transformers") == 1
    assert db.vote_count("inconnue") == 0


def test_registry_roundtrip(db: Database) -> None:
    db.add_registry_entry("Ada", "human", 0.92, AT, "req-1")
    db.add_registry_entry("Bot", "machine", 0.81, AT_LATER, "req-2")
    rows = db.registry_entries()
    assert [row["alias"] for row in rows] == ["Bot", "Ada"]
    assert rows[0]["verdict"] == "machine"
    assert rows[1]["confidence"] == pytest.approx(0.92)


def test_session_roundtrip_and_upsert(db: Database) -> None:
    db.save_session("s1", '{"step": 1}', "active", AT, AT)
    assert db.load_session("s1") == '{"step": 1}'
    db.save_session("s1", '{"step": 2}', "completed", AT, AT_LATER)
    assert db.load_session("s1") == '{"step": 2}'
    assert db.load_session("absent") is None


def test_query_failure_is_logged_with_sql(db: Database, obs: Observability) -> None:
    with pytest.raises(DatabaseQueryError):
        db.simulate_query_failure()
    groups = obs.query_groups(component="db")
    assert groups
    row = obs.query_occurrences(groups[0]["fingerprint"])[0]
    assert row["operation"] == "sqlite:admin_boom"
    assert "table_qui_nexiste_pas" in row["sql"]
    assert row["exc_type"] == "OperationalError"
    assert row["level"] == "ERROR"


def test_connection_failure_is_logged(db: Database, obs: Observability) -> None:
    with pytest.raises(DatabaseConnectionError):
        db.simulate_connection_failure()
    groups = obs.query_groups(component="db")
    assert groups
    row = obs.query_occurrences(groups[0]["fingerprint"])[0]
    assert row["operation"] == "sqlite:connect"
    assert row["exc_type"] == "OperationalError"


def test_failed_vote_logs_operation_and_redacts_params(
    tmp_path: Path, obs: Observability
) -> None:
    db = Database(tmp_path / "broken.db", obs=obs)
    db.execute("sqlite:drop_votes", "DROP TABLE votes")
    with pytest.raises(DatabaseQueryError):
        db.record_vote("crispr-cas9", "super-secret-value", AT)
    groups = obs.query_groups(component="db")
    row = obs.query_occurrences(groups[0]["fingerprint"])[0]
    assert row["operation"] == "sqlite:insert_vote"
    assert "INSERT OR IGNORE INTO votes" in row["sql"]
    assert "super-secret-value" not in (row["sql"] or "")
    assert "super-secret-value" not in (row["context"] or "")
    assert "super-secret-value" not in (row["message"] or "")


def test_purge_removes_old_entries(db: Database, obs: Observability) -> None:
    obs.log(
        level="ERROR",
        component="db",
        operation="sqlite:test",
        message="old failure",
    )
    connection = sqlite3.connect(obs._db_path)
    try:
        connection.execute("UPDATE error_log SET ts = '2000-01-01T00:00:00.000Z'")
        connection.commit()
    finally:
        connection.close()
    assert db.purge_errors(7) == 1
    assert obs.query_groups() == []
