from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest
from app.adapters.museum_loader import DEFAULT_MUSEUM_PATH, load_museum
from app.domain import museum as museum_module
from app.domain.museum import (
    InventionNotFound,
    Museum,
    MuseumDataError,
    PeriodNotFound,
    RoomNotFound,
    get_invention,
    get_museum,
    get_room,
    group_by_period,
    install_museum,
    search_inventions,
)


def test_dataset_shape(museum: Museum) -> None:
    assert museum.title == "Le Musée des Réussites de l'Humanité"
    assert len(museum.pitch) == 3
    assert len(museum.periods) == 4
    assert len(museum.rooms) == 8
    assert len(tuple(museum.iter_inventions())) == 46
    assert [period.id for period in museum.periods] == [
        "fondations",
        "percees",
        "deploiement",
        "maturite",
    ]


def test_every_room_traverses_all_periods(museum: Museum) -> None:
    for room in museum.rooms:
        groups = museum.group_by_period(room)
        assert [group.period.id for group in groups] == [p.id for p in museum.periods]
        assert all(group.inventions for group in groups)


def test_get_room_and_invention(museum: Museum) -> None:
    room = museum.get_room("sante-vivant")
    assert room.name == "Santé & Vivant"
    invention = museum.get_invention("crispr-cas9")
    assert invention.year == 2012
    assert invention.room_slug == room.slug


def test_unknown_slugs_raise_dedicated_errors(museum: Museum) -> None:
    with pytest.raises(RoomNotFound):
        museum.get_room("salle-inconnue")
    with pytest.raises(InventionNotFound):
        museum.get_invention("invention-inconnue")
    with pytest.raises(PeriodNotFound):
        museum.get_period("epoque-inconnue")


def test_search_is_accent_insensitive(museum: Museum) -> None:
    results = museum.search_inventions("genome")
    assert any(item.slug == "genome-mille-dollars" for item in results)
    results = museum.search_inventions("GÉNÉTIQUES")
    assert results


def test_search_filters(museum: Museum) -> None:
    results = museum.search_inventions("", period="percees", room="sante-vivant")
    assert {item.period for item in results} == {"percees"}
    assert {item.room_slug for item in results} == {"sante-vivant"}
    assert results
    with pytest.raises(PeriodNotFound):
        museum.search_inventions("x", period="inconnu")
    with pytest.raises(RoomNotFound):
        museum.search_inventions("x", room="inconnu")


def test_group_by_period_keeps_empty_periods(museum: Museum) -> None:
    room = museum.rooms[0]
    trimmed = replace(
        room,
        inventions=tuple(item for item in room.inventions if item.period != "maturite"),
    )
    trimmed_museum = Museum(
        title=museum.title,
        pitch=museum.pitch,
        periods=museum.periods,
        rooms=(trimmed, *museum.rooms[1:]),
    )
    groups = trimmed_museum.group_by_period(trimmed)
    assert len(groups) == 4
    assert groups[-1].period.id == "maturite"
    assert groups[-1].inventions == ()


def test_room_period_counts(museum: Museum) -> None:
    counts = museum.room_period_counts(museum.get_room("sante-vivant"))
    assert counts == {
        "fondations": 2,
        "percees": 2,
        "deploiement": 1,
        "maturite": 1,
    }


def test_duplicate_room_slug_rejected(museum: Museum) -> None:
    duplicate = museum.rooms[0]
    with pytest.raises(MuseumDataError, match="duplicate room slug"):
        Museum(
            title=museum.title,
            pitch=museum.pitch,
            periods=museum.periods,
            rooms=(duplicate, duplicate, *museum.rooms[2:]),
        )


def test_duplicate_invention_slug_rejected(museum: Museum) -> None:
    room = museum.rooms[0]
    duplicated = (room.inventions[0], *room.inventions)
    broken = replace(room, inventions=duplicated)
    with pytest.raises(MuseumDataError, match="duplicate invention slug"):
        Museum(
            title=museum.title,
            pitch=museum.pitch,
            periods=museum.periods,
            rooms=(broken, *museum.rooms[1:]),
        )


def test_unknown_period_rejected(museum: Museum) -> None:
    room = museum.rooms[0]
    broken = replace(room.inventions[0], period="inconnu")
    bad_room = replace(room, inventions=(broken, *room.inventions[1:]))
    with pytest.raises(MuseumDataError, match="unknown period"):
        Museum(
            title=museum.title,
            pitch=museum.pitch,
            periods=museum.periods,
            rooms=(bad_room, *museum.rooms[1:]),
        )


def test_year_outside_period_rejected(museum: Museum) -> None:
    room = museum.rooms[0]
    broken = replace(room.inventions[0], year=2050)
    bad_room = replace(room, inventions=(broken, *room.inventions[1:]))
    with pytest.raises(MuseumDataError, match="outside period"):
        Museum(
            title=museum.title,
            pitch=museum.pitch,
            periods=museum.periods,
            rooms=(bad_room, *museum.rooms[1:]),
        )


def test_bad_pitch_rejected(museum: Museum) -> None:
    with pytest.raises(MuseumDataError, match="pitch"):
        Museum(
            title=museum.title,
            pitch=("seulement deux lignes", "et voila"),
            periods=museum.periods,
            rooms=museum.rooms,
        )
    with pytest.raises(MuseumDataError, match="80-column"):
        Museum(
            title=museum.title,
            pitch=("a" * 81, "b", "c"),
            periods=museum.periods,
            rooms=museum.rooms,
        )


def test_bad_room_metadata_rejected(museum: Museum) -> None:
    room = museum.rooms[0]
    bad_accent = replace(room, accent="vert")
    with pytest.raises(MuseumDataError, match="accent"):
        Museum(
            title=museum.title,
            pitch=museum.pitch,
            periods=museum.periods,
            rooms=(bad_accent, *museum.rooms[1:]),
        )
    bad_ansi = replace(room, ansi=999)
    with pytest.raises(MuseumDataError, match="ANSI"):
        Museum(
            title=museum.title,
            pitch=museum.pitch,
            periods=museum.periods,
            rooms=(bad_ansi, *museum.rooms[1:]),
        )


def test_loader_rejects_missing_file(tmp_path: Path) -> None:
    with pytest.raises(MuseumDataError, match="cannot load"):
        load_museum(tmp_path / "absent.json", install=False)


def test_loader_rejects_invalid_json(tmp_path: Path) -> None:
    path = tmp_path / "museum.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(MuseumDataError, match="cannot load"):
        load_museum(path, install=False)


def test_loader_rejects_missing_key(tmp_path: Path) -> None:
    path = tmp_path / "museum.json"
    path.write_text(json.dumps({"title": "x"}), encoding="utf-8")
    with pytest.raises(MuseumDataError, match="cannot load"):
        load_museum(path, install=False)


def test_default_dataset_path_exists() -> None:
    assert DEFAULT_MUSEUM_PATH.is_file()


def test_module_level_queries(installed_museum: Museum) -> None:
    assert get_museum() is installed_museum
    assert get_room("espace-exploration").name == "Espace & Exploration"
    assert get_invention("transformers").year == 2017
    assert search_inventions("fusion", room="energie-climat")
    assert group_by_period(get_room("savoirs-lien"))[0].period.id == "fondations"


def test_module_queries_require_install(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(museum_module, "_MUSEUM", None)
    with pytest.raises(MuseumDataError, match="not been loaded"):
        get_museum()


def test_install_is_explicit(installed_museum: Museum) -> None:
    other = load_museum(DEFAULT_MUSEUM_PATH, install=False)
    assert other is not installed_museum
    install_museum(other)
    assert get_museum() is other
