"""Pydantic v2 schemas for the frozen camelCase API contract."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


def to_camel(value: str) -> str:
    """Convert snake_case field names to the camelCase contract."""
    head, *tail = value.split("_")
    return head + "".join(part.capitalize() for part in tail)


class ApiModel(BaseModel):
    """Base model that always serialises with camelCase aliases."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )


class PeriodOut(ApiModel):
    id: str
    label: str
    range: str
    summary: str


class RoomSummaryOut(ApiModel):
    slug: str
    name: str
    tagline: str
    summary: str
    accent: str
    ansi: int
    glyph: str
    invention_count: int


class MuseumOut(ApiModel):
    title: str
    pitch: list[str]
    periods: list[PeriodOut]
    rooms: list[RoomSummaryOut]


class InventionSummaryOut(ApiModel):
    slug: str
    name: str
    year: int
    teaser: str


class TimelineGroupOut(ApiModel):
    period: str
    inventions: list[InventionSummaryOut]


class RoomDetailOut(ApiModel):
    slug: str
    name: str
    tagline: str
    summary: str
    accent: str
    ansi: int
    glyph: str
    timeline: list[TimelineGroupOut]


class InventionDetailOut(ApiModel):
    slug: str
    name: str
    year: int
    period: str
    inventors: str
    room_slug: str
    story: str
    impact: str
    votes: int


class RegistryEntryOut(ApiModel):
    alias: str
    verdict: Literal["human", "machine", "uncertain"]
    confidence: float
    at: str


class RegistryOut(ApiModel):
    humans: int
    machines: int
    entries: list[RegistryEntryOut]


class VoteIn(ApiModel):
    alias: str | None = Field(default=None, max_length=48)


class VoteOut(ApiModel):
    slug: str
    votes: int


class GuardianSessionOut(ApiModel):
    session_id: str
    step: int
    total: int
    question: str


class GuardianAnswerIn(ApiModel):
    answer: str = Field(min_length=1, max_length=2000)


class GuardianSignalOut(ApiModel):
    name: str
    weight: float
    note: str


class GuardianVerdictOut(ApiModel):
    label: Literal["human", "machine", "uncertain"]
    confidence: float = Field(ge=0.0, le=1.0)
    reasoning: str
    signals: list[GuardianSignalOut]


class GuardianStateOut(ApiModel):
    session_id: str
    step: int
    total: int
    question: str | None
    status: Literal["active", "completed", "abandoned"]
    verdict: GuardianVerdictOut | None = None


class GuardianAnswerOut(ApiModel):
    reply: str
    step: int
    total: int
    question: str | None = None
    verdict: GuardianVerdictOut | None = None


class AbandonOut(ApiModel):
    ok: bool = True


class ErrorDetail(ApiModel):
    code: str
    message: str


class ErrorEnvelope(ApiModel):
    error: ErrorDetail
