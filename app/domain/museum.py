"""Pure domain queries over the frozen museum dataset."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

PERIOD_COUNT = 4
ROOM_COUNT = 8
PITCH_LINES = 3
TERMINAL_WIDTH = 80
ACCENT_PATTERN = re.compile(r"#[0-9a-fA-F]{6}")
RANGE_PATTERN = re.compile(r"(\d{4})-(\d{4})")


class MuseumDataError(RuntimeError):
    """Raised when the frozen dataset violates the domain contract."""


class RoomNotFound(KeyError):
    """Raised when a room slug is unknown."""


class InventionNotFound(KeyError):
    """Raised when an invention slug is unknown."""


class PeriodNotFound(KeyError):
    """Raised when a period id is unknown."""


@dataclass(frozen=True, slots=True)
class Period:
    """One chronological period of the museum."""

    id: str
    label: str
    range: str
    summary: str
    start_year: int
    end_year: int


@dataclass(frozen=True, slots=True)
class Invention:
    """One invention, attached to its room and period."""

    slug: str
    name: str
    year: int
    period: str
    inventors: str
    teaser: str
    story: str
    impact: str
    room_slug: str


@dataclass(frozen=True, slots=True)
class Room:
    """One thematic room and its inventions."""

    slug: str
    name: str
    tagline: str
    summary: str
    accent: str
    ansi: int
    glyph: str
    inventions: tuple[Invention, ...]


@dataclass(frozen=True, slots=True)
class PeriodGroup:
    """Inventions of one room for one period, possibly empty."""

    period: Period
    inventions: tuple[Invention, ...]


@dataclass(frozen=True)
class Museum:
    """Validated, indexed museum dataset."""

    title: str
    pitch: tuple[str, str, str]
    periods: tuple[Period, ...]
    rooms: tuple[Room, ...]
    rooms_by_slug: Mapping[str, Room] = field(init=False, repr=False, compare=False)
    inventions_by_slug: Mapping[str, Invention] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        self._validate()
        rooms_by_slug = MappingProxyType({room.slug: room for room in self.rooms})
        inventions_by_slug = MappingProxyType(
            {invention.slug: invention for room in self.rooms for invention in room.inventions}
        )
        object.__setattr__(self, "rooms_by_slug", rooms_by_slug)
        object.__setattr__(self, "inventions_by_slug", inventions_by_slug)

    def _validate(self) -> None:
        self._validate_header()
        period_ids = self._validate_periods()
        self._validate_rooms(period_ids)

    def _validate_header(self) -> None:
        if not self.title.strip():
            raise MuseumDataError("museum title is empty")
        if len(self.pitch) != PITCH_LINES:
            raise MuseumDataError(f"pitch must contain exactly {PITCH_LINES} lines")
        for line in self.pitch:
            if not line.strip():
                raise MuseumDataError("pitch lines must not be empty")
            if len(line) > TERMINAL_WIDTH:
                raise MuseumDataError("pitch line exceeds the 80-column terminal width")
        if len(self.periods) != PERIOD_COUNT:
            raise MuseumDataError(f"museum must define exactly {PERIOD_COUNT} periods")
        if len(self.rooms) != ROOM_COUNT:
            raise MuseumDataError(f"museum must define exactly {ROOM_COUNT} rooms")

    def _validate_periods(self) -> set[str]:
        period_ids: set[str] = set()
        for period in self.periods:
            if period.id in period_ids:
                raise MuseumDataError(f"duplicate period id: {period.id}")
            period_ids.add(period.id)
            match = RANGE_PATTERN.fullmatch(period.range)
            if match is None:
                raise MuseumDataError(f"period {period.id} has an invalid range: {period.range}")
            start_year, end_year = (int(part) for part in match.groups())
            if start_year > end_year:
                raise MuseumDataError(f"period {period.id} starts after it ends")
            if period.start_year != start_year or period.end_year != end_year:
                raise MuseumDataError(f"period {period.id} range metadata is inconsistent")
        return period_ids

    def _validate_rooms(self, period_ids: set[str]) -> None:
        room_slugs: set[str] = set()
        invention_slugs: set[str] = set()
        for room in self.rooms:
            if room.slug in room_slugs:
                raise MuseumDataError(f"duplicate room slug: {room.slug}")
            room_slugs.add(room.slug)
            if not room.glyph:
                raise MuseumDataError(f"room {room.slug} has no glyph")
            if ACCENT_PATTERN.fullmatch(room.accent) is None:
                raise MuseumDataError(f"room {room.slug} has an invalid accent: {room.accent}")
            if not 0 <= room.ansi <= 255:
                raise MuseumDataError(f"room {room.slug} has an invalid ANSI code: {room.ansi}")
            for invention in room.inventions:
                _validate_invention(invention, room.slug, period_ids, self.periods, invention_slugs)

    def get_room(self, slug: str) -> Room:
        """Return a room by slug or raise RoomNotFound."""
        try:
            return self.rooms_by_slug[slug]
        except KeyError as exc:
            raise RoomNotFound(f"unknown room: {slug}") from exc

    def get_invention(self, slug: str) -> Invention:
        """Return an invention by slug or raise InventionNotFound."""
        try:
            return self.inventions_by_slug[slug]
        except KeyError as exc:
            raise InventionNotFound(f"unknown invention: {slug}") from exc

    def get_period(self, period_id: str) -> Period:
        """Return a period by id or raise PeriodNotFound."""
        for period in self.periods:
            if period.id == period_id:
                return period
        raise PeriodNotFound(f"unknown period: {period_id}")

    def group_by_period(self, room: Room) -> tuple[PeriodGroup, ...]:
        """Group a room's inventions by period, always returning all periods."""
        groups: list[PeriodGroup] = []
        for period in self.periods:
            inventions = tuple(item for item in room.inventions if item.period == period.id)
            groups.append(PeriodGroup(period=period, inventions=inventions))
        return tuple(groups)

    def search_inventions(
        self,
        query: str,
        period: str | None = None,
        room: str | None = None,
    ) -> tuple[Invention, ...]:
        """Search inventions by text, optionally filtered by period and room."""
        if period is not None:
            self.get_period(period)
        if room is not None:
            self.get_room(room)
        needle = _fold(query)
        matches: list[Invention] = []
        for candidate in self.inventions_by_slug.values():
            if period is not None and candidate.period != period:
                continue
            if room is not None and candidate.room_slug != room:
                continue
            haystack = _fold(
                " ".join(
                    (
                        candidate.slug,
                        candidate.name,
                        candidate.inventors,
                        candidate.teaser,
                        candidate.story,
                        candidate.impact,
                    )
                )
            )
            if needle in haystack:
                matches.append(candidate)
        matches.sort(key=lambda item: (item.year, item.slug))
        return tuple(matches)

    def room_period_counts(self, room: Room) -> Mapping[str, int]:
        """Return the number of inventions per period for one room."""
        return MappingProxyType(
            {period.id: sum(1 for item in room.inventions if item.period == period.id)
             for period in self.periods}
        )

    def iter_inventions(self) -> Iterable[Invention]:
        """Iterate over every invention in file order."""
        for room in self.rooms:
            yield from room.inventions


def _fold(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text.casefold())
    return "".join(char for char in normalized if not unicodedata.combining(char))


def _validate_invention(
    invention: Invention,
    room_slug: str,
    period_ids: set[str],
    periods: tuple[Period, ...],
    invention_slugs: set[str],
) -> None:
    if invention.slug in invention_slugs:
        raise MuseumDataError(f"duplicate invention slug: {invention.slug}")
    invention_slugs.add(invention.slug)
    if invention.period not in period_ids:
        raise MuseumDataError(
            f"invention {invention.slug} references unknown period {invention.period}"
        )
    period = next(item for item in periods if item.id == invention.period)
    if not period.start_year <= invention.year <= period.end_year:
        raise MuseumDataError(
            f"invention {invention.slug} year {invention.year} "
            f"is outside period {period.id}"
        )
    if invention.room_slug != room_slug:
        raise MuseumDataError(f"invention {invention.slug} has an inconsistent room slug")


_MUSEUM: Museum | None = None


def install_museum(museum: Museum) -> None:
    """Install the process-wide immutable museum after startup validation."""
    global _MUSEUM
    _MUSEUM = museum


def get_museum() -> Museum:
    """Return the installed museum or fail loudly if startup skipped loading."""
    if _MUSEUM is None:
        raise MuseumDataError("museum dataset has not been loaded")
    return _MUSEUM


def get_room(slug: str) -> Room:
    """Return a room from the installed museum."""
    return get_museum().get_room(slug)


def get_invention(slug: str) -> Invention:
    """Return an invention from the installed museum."""
    return get_museum().get_invention(slug)


def search_inventions(
    query: str,
    period: str | None = None,
    room: str | None = None,
) -> tuple[Invention, ...]:
    """Search the installed museum."""
    return get_museum().search_inventions(query, period=period, room=room)


def group_by_period(room: Room) -> tuple[PeriodGroup, ...]:
    """Group a room by period using the installed museum."""
    return get_museum().group_by_period(room)
