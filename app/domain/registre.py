"""Pure registry state: signatures, verdicts and human/machine counts."""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

ALIAS_MAX_LENGTH = 48
CONFIDENCE_MIN = 0.0
CONFIDENCE_MAX = 1.0


class RegistryError(RuntimeError):
    """Raised when a registry entry violates the domain contract."""


class VerdictLabel(StrEnum):
    """The three possible guardian conclusions."""

    HUMAN = "human"
    MACHINE = "machine"
    UNCERTAIN = "uncertain"


@dataclass(frozen=True, slots=True)
class RegistryEntry:
    """One signed registry line."""

    alias: str
    verdict: VerdictLabel
    confidence: float
    at: str


@dataclass(frozen=True, slots=True)
class RegistrySummary:
    """Aggregated view served to both web and terminal clients."""

    humans: int
    machines: int
    entries: tuple[RegistryEntry, ...]


def normalize_alias(alias: str) -> str:
    """Collapse whitespace and enforce the alias length limit."""
    cleaned = " ".join(alias.split())
    if not cleaned:
        raise RegistryError("alias must not be empty")
    if len(cleaned) > ALIAS_MAX_LENGTH:
        raise RegistryError(f"alias must be at most {ALIAS_MAX_LENGTH} characters")
    return cleaned


def clamp_confidence(value: float) -> float:
    """Clamp a confidence into [0, 1], rejecting NaN and infinity."""
    if not math.isfinite(value):
        raise RegistryError("confidence must be a finite number")
    return min(CONFIDENCE_MAX, max(CONFIDENCE_MIN, value))


def make_entry(alias: str, verdict: str, confidence: float, at: str) -> RegistryEntry:
    """Validate and build a registry entry."""
    try:
        label = VerdictLabel(verdict)
    except ValueError as exc:
        raise RegistryError(f"unknown verdict: {verdict}") from exc
    if not at.strip():
        raise RegistryError("registry timestamp is required")
    return RegistryEntry(
        alias=normalize_alias(alias),
        verdict=label,
        confidence=clamp_confidence(confidence),
        at=at,
    )


def summarize(entries: Iterable[RegistryEntry]) -> RegistrySummary:
    """Count confirmed humans and unmasked machines, preserving entry order."""
    items = tuple(entries)
    humans = sum(1 for entry in items if entry.verdict is VerdictLabel.HUMAN)
    machines = sum(1 for entry in items if entry.verdict is VerdictLabel.MACHINE)
    return RegistrySummary(humans=humans, machines=machines, entries=items)


def counts_toward_registry(entry: RegistryEntry) -> bool:
    """Return whether a verdict is conclusive enough to move a counter."""
    return entry.verdict in (VerdictLabel.HUMAN, VerdictLabel.MACHINE)
