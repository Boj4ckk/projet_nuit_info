"""Frozen JSON API routes: museum, rooms, inventions, votes and registry."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Body

from app.adapters.http.errors import ApiError
from app.adapters.http.schemas import (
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
from app.adapters.services import MuseumService
from app.domain.museum import Invention, InventionNotFound, Museum, Room, RoomNotFound
from app.domain.registre import RegistryError, RegistrySummary


def build_api_router(service: MuseumService) -> APIRouter:
    """Build the JSON router around a museum service."""
    router = APIRouter(prefix="/api", tags=["museum"])

    @router.get("/museum", response_model=MuseumOut)
    def get_museum_endpoint() -> MuseumOut:
        return _museum_out(service.museum)

    @router.get("/rooms/{slug}", response_model=RoomDetailOut)
    def get_room_endpoint(slug: str) -> RoomDetailOut:
        try:
            room = service.get_room(slug)
        except RoomNotFound as exc:
            raise ApiError(404, "room_not_found", _detail(exc)) from exc
        return _room_out(service, room)

    @router.get("/inventions/{slug}", response_model=InventionDetailOut)
    def get_invention_endpoint(slug: str) -> InventionDetailOut:
        try:
            invention = service.get_invention(slug)
        except InventionNotFound as exc:
            raise ApiError(404, "invention_not_found", _detail(exc)) from exc
        return _invention_out(invention, service.db.vote_count(slug))

    @router.get("/registry", response_model=RegistryOut)
    def get_registry_endpoint() -> RegistryOut:
        return _registry_out(service.registry())

    @router.post("/inventions/{slug}/vote", response_model=VoteOut)
    def vote_endpoint(
        slug: str, payload: Annotated[VoteIn | None, Body()] = None
    ) -> VoteOut:
        alias = payload.alias if payload is not None else None
        try:
            voted_slug, votes = service.vote(slug, alias)
        except InventionNotFound as exc:
            raise ApiError(404, "invention_not_found", _detail(exc)) from exc
        except RegistryError as exc:
            raise ApiError(400, "invalid_alias", _detail(exc)) from exc
        return VoteOut(slug=voted_slug, votes=votes)

    return router


def _detail(exc: BaseException) -> str:
    return str(exc.args[0]) if exc.args else str(exc)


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
