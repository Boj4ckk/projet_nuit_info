"""Application services orchestrating the pure domain and SQLite adapters."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import uuid4

from app.adapters.db import Database
from app.adapters.obs.logger import Observability, utc_now
from app.config import Settings
from app.domain.museum import Invention, Museum, PeriodGroup, Room
from app.domain.registre import (
    RegistryEntry,
    RegistrySummary,
    make_entry,
    normalize_alias,
    summarize,
)


@dataclass(frozen=True, slots=True)
class MuseumService:
    """Read the museum and write votes and registry entries."""

    museum: Museum
    db: Database

    def list_rooms(self) -> tuple[Room, ...]:
        """Return every room in file order."""
        return self.museum.rooms

    def get_room(self, slug: str) -> Room:
        """Return one room or raise RoomNotFound."""
        return self.museum.get_room(slug)

    def get_invention(self, slug: str) -> Invention:
        """Return one invention or raise InventionNotFound."""
        return self.museum.get_invention(slug)

    def room_timeline(self, room: Room) -> tuple[PeriodGroup, ...]:
        """Return the room timeline with all four periods."""
        return self.museum.group_by_period(room)

    def search(
        self,
        query: str,
        period: str | None = None,
        room: str | None = None,
    ) -> tuple[Invention, ...]:
        """Search inventions with optional filters."""
        return self.museum.search_inventions(query, period=period, room=room)

    def vote_count(self, slug: str) -> int:
        """Return the current tally for an existing invention."""
        self.museum.get_invention(slug)
        return self.db.vote_count(slug)

    def vote(self, slug: str, alias: str | None) -> tuple[str, int]:
        """Record a vote idempotently per alias and return the new tally."""
        self.museum.get_invention(slug)
        # Anonymous calls cannot be idempotent: each one is a distinct visitor.
        clean_alias = (
            normalize_alias(alias)
            if alias is not None and alias.strip()
            else f"anonyme-{uuid4().hex[:8]}"
        )
        votes = self.db.record_vote(slug, clean_alias, utc_now())
        return slug, votes

    def registry(self) -> RegistrySummary:
        """Return the newest registry entries and conclusive counts."""
        entries = tuple(
            make_entry(
                alias=row["alias"],
                verdict=row["verdict"],
                confidence=float(row["confidence"]),
                at=row["at"],
            )
            for row in self.db.registry_entries()
        )
        return summarize(entries)

    def registry_entries(self) -> tuple[RegistryEntry, ...]:
        """Return the newest registry entries without aggregation."""
        return self.registry().entries


@dataclass(frozen=True, slots=True)
class Services:
    """Dependency container shared by HTTP, terminal and MCP adapters."""

    settings: Settings
    obs: Observability
    db: Database
    museum: Museum
    museum_service: MuseumService
