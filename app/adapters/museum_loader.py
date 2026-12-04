"""JSON/Pydantic loader that validates and installs the frozen museum dataset."""

from __future__ import annotations

import json
import re
from pathlib import Path

from pydantic import BaseModel, ConfigDict, ValidationError

from app.domain.museum import (
    Invention,
    Museum,
    MuseumDataError,
    Period,
    Room,
    install_museum,
)

DEFAULT_MUSEUM_PATH = Path(__file__).resolve().parents[2] / "data" / "museum.json"
RANGE_PATTERN = re.compile(r"(\d{4})-(\d{4})")


class PeriodPayload(BaseModel):
    """Pydantic shape of one period in the frozen JSON file."""

    model_config = ConfigDict(extra="ignore")

    id: str
    label: str
    range: str
    summary: str


class InventionPayload(BaseModel):
    """Pydantic shape of one invention in the frozen JSON file."""

    model_config = ConfigDict(extra="ignore")

    slug: str
    name: str
    year: int
    period: str
    inventors: str
    teaser: str
    story: str
    impact: str


class RoomPayload(BaseModel):
    """Pydantic shape of one room in the frozen JSON file."""

    model_config = ConfigDict(extra="ignore")

    slug: str
    name: str
    tagline: str
    summary: str
    accent: str
    ansi: int
    glyph: str
    inventions: list[InventionPayload]


class MuseumPayload(BaseModel):
    """Pydantic shape of the whole frozen JSON file."""

    model_config = ConfigDict(extra="ignore")

    title: str
    pitch: list[str]
    periods: list[PeriodPayload]
    rooms: list[RoomPayload]


def load_museum(path: str | Path = DEFAULT_MUSEUM_PATH, *, install: bool = True) -> Museum:
    """Read, validate, index and optionally install the museum dataset."""
    source = Path(path)
    try:
        raw = source.read_text(encoding="utf-8")
        payload = MuseumPayload.model_validate_json(raw)
    except (OSError, UnicodeError, json.JSONDecodeError, ValidationError) as exc:
        raise MuseumDataError(f"cannot load museum dataset {source}: {exc}") from exc
    museum = _to_domain(payload)
    if install:
        install_museum(museum)
    return museum


def _to_domain(payload: MuseumPayload) -> Museum:
    periods = tuple(_to_period(item) for item in payload.periods)
    rooms = tuple(_to_room(item) for item in payload.rooms)
    pitch = tuple(payload.pitch)
    if len(pitch) != 3:
        raise MuseumDataError("pitch must contain exactly 3 lines")
    return Museum(
        title=payload.title,
        pitch=(pitch[0], pitch[1], pitch[2]),
        periods=periods,
        rooms=rooms,
    )


def _to_period(payload: PeriodPayload) -> Period:
    match = RANGE_PATTERN.fullmatch(payload.range)
    if match is None:
        raise MuseumDataError(f"period {payload.id} has an invalid range: {payload.range}")
    start_year, end_year = (int(part) for part in match.groups())
    return Period(
        id=payload.id,
        label=payload.label,
        range=payload.range,
        summary=payload.summary,
        start_year=start_year,
        end_year=end_year,
    )


def _to_room(payload: RoomPayload) -> Room:
    inventions = tuple(
        Invention(
            slug=item.slug,
            name=item.name,
            year=item.year,
            period=item.period,
            inventors=item.inventors,
            teaser=item.teaser,
            story=item.story,
            impact=item.impact,
            room_slug=payload.slug,
        )
        for item in payload.inventions
    )
    return Room(
        slug=payload.slug,
        name=payload.name,
        tagline=payload.tagline,
        summary=payload.summary,
        accent=payload.accent,
        ansi=payload.ansi,
        glyph=payload.glyph,
        inventions=inventions,
    )
