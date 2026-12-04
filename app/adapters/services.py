"""Application services orchestrating the pure domain and SQLite adapters."""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from typing import cast
from uuid import uuid4

from app.adapters.db import Database
from app.adapters.llm.gardien_llm import GuardianLLM
from app.adapters.obs.logger import Observability, get_request_id, utc_now
from app.config import Settings
from app.domain.gardien import (
    GuardianError,
    GuardianSession,
    GuardianSessionNotFound,
    GuardianTurn,
    abandon_session,
    compute_signals,
    decide_verdict,
    fallback_reply,
    from_payload,
    record_answer,
    start_session,
    to_payload,
)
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
class GuardianService:
    """Persist interrogations and combine deterministic signals with the LLM."""

    db: Database
    obs: Observability
    llm: GuardianLLM | None = None

    def start(self, now: str | None = None) -> GuardianSession:
        """Create and persist a fresh six-turn interrogation."""
        timestamp = now or utc_now()
        session = start_session(f"{uuid4().hex[:12]}-2046", timestamp)
        self._save(session)
        return session

    def get(self, session_id: str) -> GuardianSession:
        """Load one session or raise GuardianSessionNotFound."""
        payload = self.db.load_session(session_id)
        if payload is None:
            raise GuardianSessionNotFound(f"unknown guardian session: {session_id}")
        try:
            return from_payload(json.loads(payload))
        except (json.JSONDecodeError, GuardianError) as exc:
            raise GuardianError("corrupt guardian session payload") from exc

    def answer(self, session_id: str, answer: str, now: str | None = None) -> GuardianTurn:
        """Record an answer, optionally decorate it with the LLM, then persist."""
        timestamp = now or utc_now()
        session = self.get(session_id)
        current_question = session.question or ""
        updated = record_answer(session, answer, timestamp)
        final = updated.status == "completed"
        result = None
        if self.llm is not None:
            result = self.llm.complete(
                question=current_question,
                answer=answer,
                history=session.answers,
                step=updated.step,
                total=updated.total,
                final=final,
                signals=compute_signals(updated) if final else (),
            )
        if final:
            verdict = decide_verdict(
                updated,
                llm_reasoning=result.reasoning if result else None,
                llm_confidence=result.confidence if result else None,
            )
            updated = cast(GuardianSession, replace(updated, verdict=verdict))
            self._save(updated)
            self._record_registry(updated, timestamp)
        else:
            self._save(updated)
        reply = result.reply if result and result.reply else fallback_reply(updated, answer)
        return GuardianTurn(
            session=updated,
            reply=reply,
            question=updated.question,
            verdict=updated.verdict,
        )

    def abandon(self, session_id: str, now: str | None = None) -> GuardianSession:
        """Close an active session without adding a registry entry."""
        timestamp = now or utc_now()
        session = self.get(session_id)
        updated = abandon_session(session, timestamp)
        if updated != session:
            self._save(updated)
        return updated

    def _save(self, session: GuardianSession) -> None:
        payload = json.dumps(to_payload(session), ensure_ascii=False)
        self.db.save_session(
            session.session_id,
            payload,
            session.status,
            session.created_at,
            session.updated_at,
        )

    def _record_registry(self, session: GuardianSession, at: str) -> None:
        verdict = session.verdict
        if verdict is None:
            return
        self.db.add_registry_entry(
            alias=f"visiteur-{session.session_id[:8]}",
            verdict=verdict.label.value,
            confidence=verdict.confidence,
            at=at,
            request_id=get_request_id() or None,
        )


@dataclass(frozen=True, slots=True)
class Services:
    """Dependency container shared by HTTP, terminal and MCP adapters."""

    settings: Settings
    obs: Observability
    db: Database
    museum: Museum
    museum_service: MuseumService
    guardian_service: GuardianService
