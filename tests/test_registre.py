from __future__ import annotations

import math

import pytest
from app.domain.registre import (
    ALIAS_MAX_LENGTH,
    RegistryEntry,
    RegistryError,
    VerdictLabel,
    clamp_confidence,
    counts_toward_registry,
    make_entry,
    normalize_alias,
    summarize,
)


def test_normalize_alias_collapses_whitespace() -> None:
    assert normalize_alias("  Ada   Lovelace ") == "Ada Lovelace"


def test_normalize_alias_rejects_empty_and_long() -> None:
    with pytest.raises(RegistryError, match="empty"):
        normalize_alias("   ")
    with pytest.raises(RegistryError, match="at most"):
        normalize_alias("x" * (ALIAS_MAX_LENGTH + 1))


def test_clamp_confidence() -> None:
    assert clamp_confidence(-0.5) == 0.0
    assert clamp_confidence(1.5) == 1.0
    assert clamp_confidence(0.42) == 0.42
    with pytest.raises(RegistryError, match="finite"):
        clamp_confidence(math.nan)
    with pytest.raises(RegistryError, match="finite"):
        clamp_confidence(math.inf)


def test_make_entry() -> None:
    entry = make_entry(" Ada ", "human", 1.4, "2026-12-04T01:00:00.000Z")
    assert entry.alias == "Ada"
    assert entry.verdict is VerdictLabel.HUMAN
    assert entry.confidence == 1.0
    with pytest.raises(RegistryError, match="unknown verdict"):
        make_entry("Ada", "robot", 0.5, "2026-12-04T01:00:00.000Z")
    with pytest.raises(RegistryError, match="timestamp"):
        make_entry("Ada", "human", 0.5, " ")


def test_summarize_counts_only_conclusive_verdicts() -> None:
    entries = (
        make_entry("Ada", "human", 0.9, "2026-12-04T01:00:00.000Z"),
        make_entry("Bot", "machine", 0.8, "2026-12-04T01:01:00.000Z"),
        make_entry("Mystere", "uncertain", 0.4, "2026-12-04T01:02:00.000Z"),
        make_entry("Grace", "human", 0.7, "2026-12-04T01:03:00.000Z"),
    )
    summary = summarize(entries)
    assert summary.humans == 2
    assert summary.machines == 1
    assert summary.entries == entries
    assert counts_toward_registry(entries[0])
    assert counts_toward_registry(entries[1])
    assert not counts_toward_registry(entries[2])


def test_registry_entry_is_frozen() -> None:
    entry = RegistryEntry(
        alias="Ada",
        verdict=VerdictLabel.HUMAN,
        confidence=0.9,
        at="2026-12-04T01:00:00.000Z",
    )
    with pytest.raises(AttributeError):
        entry.alias = "Grace"  # type: ignore[misc]
