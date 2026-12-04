"""Frozen JSON API routes: museum, rooms, inventions, votes and registry."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Body

from app.adapters.http.errors import ApiError
from app.adapters.http.schemas import (
    AbandonOut,
    GuardianAnswerIn,
    GuardianAnswerOut,
    GuardianSessionOut,
    GuardianSignalOut,
    GuardianStateOut,
    GuardianVerdictOut,
    InventionDetailOut,
    InventionSummaryOut,
    MuseumOut,
    PeriodOut,
    RegistryEntryOut,
    RegistryOut,
    RoomDetailOut,
    RoomSummaryOut,
    TimelineGroupOut,
    VoteIn,
    VoteOut,
)
from app.adapters.services import GuardianService, MuseumService
from app.domain.gardien import (
    GuardianAnswerError,
    GuardianError,
    GuardianSession,
    GuardianSessionClosed,
    GuardianSessionNotFound,
    GuardianTurn,
    GuardianVerdict,
)
from app.domain.museum import Invention, InventionNotFound, Museum, Room, RoomNotFound
from app.domain.registre import RegistryError, RegistrySummary


def build_api_router(service: MuseumService, guardian: GuardianService) -> APIRouter:
    """Build the JSON router around museum and guardian services."""
    router = APIRouter(prefix="/api", tags=["museum"])

    @router.get("/museum")
    def get_museum_endpoint() -> MuseumOut:
        return _museum_out(service.museum)

    @router.get("/rooms/{slug}")
    def get_room_endpoint(slug: str) -> RoomDetailOut:
        return _room_out(service, _room_detail(service, slug))

    @router.get("/inventions/{slug}")
    def get_invention_endpoint(slug: str) -> InventionDetailOut:
        invention = _invention_detail(service, slug)
        return _invention_out(invention, service.db.vote_count(slug))

    @router.get("/registry")
    def get_registry_endpoint() -> RegistryOut:
        return _registry_out(service.registry())

    @router.post("/inventions/{slug}/vote")
    def vote_endpoint(
        slug: str, payload: Annotated[VoteIn | None, Body()] = None
    ) -> VoteOut:
        alias = payload.alias if payload is not None else None
        voted_slug, votes = _vote(service, slug, alias)
        return VoteOut(slug=voted_slug, votes=votes)

    @router.post("/guardian/sessions")
    def start_guardian_endpoint() -> GuardianSessionOut:
        return _guardian_session_out(guardian.start())

    @router.get("/guardian/sessions/{session_id}")
    def get_guardian_endpoint(session_id: str) -> GuardianStateOut:
        session = _guardian_get(guardian, session_id)
        return GuardianStateOut(
            session_id=session.session_id,
            step=_step(session),
            total=session.total,
            question=session.question,
            status=session.status,
            verdict=_verdict_out(session.verdict),
        )

    @router.post(
        "/guardian/sessions/{session_id}/answers",
    )
    def answer_guardian_endpoint(
        session_id: str, payload: GuardianAnswerIn
    ) -> GuardianAnswerOut:
        turn = _guardian_answer(guardian, session_id, payload.answer)
        return GuardianAnswerOut(
            reply=turn.reply,
            step=_step(turn.session),
            total=turn.session.total,
            question=turn.question,
            verdict=_verdict_out(turn.verdict),
        )

    @router.post(
        "/guardian/sessions/{session_id}/abandon",
    )
    def abandon_guardian_endpoint(session_id: str) -> AbandonOut:
        _guardian_abandon(guardian, session_id)
        return AbandonOut()

    return router


def _room_detail(service: MuseumService, slug: str) -> Room:
    try:
        return service.get_room(slug)
    except RoomNotFound as exc:
        raise ApiError(404, "room_not_found", _detail(exc)) from exc


def _invention_detail(service: MuseumService, slug: str) -> Invention:
    try:
        return service.get_invention(slug)
    except InventionNotFound as exc:
        raise ApiError(404, "invention_not_found", _detail(exc)) from exc


def _vote(service: MuseumService, slug: str, alias: str | None) -> tuple[str, int]:
    try:
        return service.vote(slug, alias)
    except InventionNotFound as exc:
        raise ApiError(404, "invention_not_found", _detail(exc)) from exc
    except RegistryError as exc:
        raise ApiError(400, "invalid_alias", _detail(exc)) from exc


def _guardian_get(guardian: GuardianService, session_id: str) -> GuardianSession:
    try:
        return guardian.get(session_id)
    except GuardianSessionNotFound as exc:
        raise _guardian_api_error(exc) from exc


def _guardian_answer(
    guardian: GuardianService,
    session_id: str,
    answer: str,
) -> GuardianTurn:
    try:
        return guardian.answer(session_id, answer)
    except GuardianError as exc:
        raise _guardian_api_error(exc) from exc


def _guardian_abandon(guardian: GuardianService, session_id: str) -> None:
    try:
        guardian.abandon(session_id)
    except GuardianSessionNotFound as exc:
        raise _guardian_api_error(exc) from exc


def _detail(exc: BaseException) -> str:
    return str(exc.args[0]) if exc.args else str(exc)


def _guardian_api_error(exc: GuardianError) -> ApiError:
    if isinstance(exc, GuardianSessionNotFound):
        return ApiError(404, "guardian_session_not_found", _detail(exc))
    if isinstance(exc, GuardianSessionClosed):
        return ApiError(409, "guardian_session_closed", _detail(exc))
    if isinstance(exc, GuardianAnswerError):
        return ApiError(422, "invalid_answer", _detail(exc))
    return ApiError(400, "guardian_error", _detail(exc))


def _step(session: GuardianSession) -> int:
    return min(session.step + 1, session.total)


def _guardian_session_out(session: GuardianSession) -> GuardianSessionOut:
    return GuardianSessionOut(
        session_id=session.session_id,
        step=_step(session),
        total=session.total,
        question=session.question or "",
    )


def _verdict_out(verdict: GuardianVerdict | None) -> GuardianVerdictOut | None:
    if verdict is None:
        return None
    return GuardianVerdictOut(
        label=verdict.label.value,
        confidence=verdict.confidence,
        reasoning=verdict.reasoning,
        signals=[
            GuardianSignalOut(name=signal.name, weight=signal.weight, note=signal.note)
            for signal in verdict.signals
        ],
    )


def _museum_out(museum: Museum) -> MuseumOut:
    return MuseumOut(
        title=museum.title,
        pitch=list(museum.pitch),
        periods=[
            PeriodOut(
                id=period.id,
                label=period.label,
                range=period.range,
                summary=period.summary,
            )
            for period in museum.periods
        ],
        rooms=[
            RoomSummaryOut(
                slug=room.slug,
                name=room.name,
                tagline=room.tagline,
                summary=room.summary,
                accent=room.accent,
                ansi=room.ansi,
                glyph=room.glyph,
                invention_count=len(room.inventions),
            )
            for room in museum.rooms
        ],
    )


def _room_out(service: MuseumService, room: Room) -> RoomDetailOut:
    timeline = [
        TimelineGroupOut(
            period=group.period.id,
            inventions=[
                InventionSummaryOut(
                    slug=invention.slug,
                    name=invention.name,
                    year=invention.year,
                    teaser=invention.teaser,
                )
                for invention in group.inventions
            ],
        )
        for group in service.room_timeline(room)
    ]
    return RoomDetailOut(
        slug=room.slug,
        name=room.name,
        tagline=room.tagline,
        summary=room.summary,
        accent=room.accent,
        ansi=room.ansi,
        glyph=room.glyph,
        timeline=timeline,
    )


def _invention_out(invention: Invention, votes: int) -> InventionDetailOut:
    return InventionDetailOut(
        slug=invention.slug,
        name=invention.name,
        year=invention.year,
        period=invention.period,
        inventors=invention.inventors,
        room_slug=invention.room_slug,
        story=invention.story,
        impact=invention.impact,
        votes=votes,
    )


def _registry_out(summary: RegistrySummary) -> RegistryOut:
    return RegistryOut(
        humans=summary.humans,
        machines=summary.machines,
        entries=[
            RegistryEntryOut(
                alias=entry.alias,
                verdict=entry.verdict.value,
                confidence=entry.confidence,
                at=entry.at,
            )
            for entry in summary.entries
        ],
    )
