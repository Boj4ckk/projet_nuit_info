from __future__ import annotations

import re

import pytest
from app.adapters.render.text import (
    RESET,
    TERMINAL_WIDTH,
    ansi,
    box,
    pad,
    rule,
    table,
    truncate,
    visible_width,
    wrap,
)

HTML_TAG = re.compile(r"<[A-Za-z/][^>]*>")


def assert_fits(lines: list[str], width: int = TERMINAL_WIDTH) -> None:
    for line in lines:
        assert visible_width(line) <= width, line


def test_visible_width_ignores_ansi() -> None:
    assert visible_width("hello") == 5
    assert visible_width(ansi("hello", 120)) == 5
    assert visible_width("\x1b[1;31mhello\x1b[0m") == 5
    assert visible_width("café") == 4
    assert visible_width("e\u0301") == 1
    assert visible_width("漢") == 2


def test_truncate_preserves_ansi_and_width() -> None:
    colored = ansi("abcdef", 120)
    clipped = truncate(colored, 3)
    assert visible_width(clipped) == 3
    assert clipped.endswith(RESET)
    assert truncate("abcdef", 0) == ""
    assert visible_width(truncate("abcdef", 10)) == 6


def test_pad_alignments() -> None:
    assert visible_width(pad("abc", 6)) == 6
    assert pad("abc", 6) == "abc   "
    assert pad("abc", 6, align="right") == "   abc"
    assert pad("abc", 6, align="center") == " abc  "
    assert visible_width(pad(ansi("abc", 120), 6)) == 6
    assert visible_width(pad("abcdef", 3)) == 3


def test_wrap_long_text_and_words() -> None:
    text = " ".join(["mot"] * 60)
    lines = wrap(text, 20)
    assert all(visible_width(line) <= 20 for line in lines)
    assert " ".join(lines).split() == text.split()
    long_word = wrap("x" * 55, 10)
    assert [visible_width(line) for line in long_word] == [10] * 5 + [5]


def test_wrap_handles_ansi_and_newlines() -> None:
    lines = wrap(ansi("hello world", 120), 5)
    assert [visible_width(line) for line in lines] == [5, 5]
    assert all(line.endswith(RESET) for line in lines)
    assert wrap("premiere\nseconde", 80) == ["premiere", "seconde"]
    assert wrap("", 80) == [""]


def test_wrap_rejects_bad_width() -> None:
    with pytest.raises(ValueError, match="positive"):
        wrap("hello", 0)


def test_rule_exact_width() -> None:
    assert visible_width(rule(80)) == 80
    assert rule(10) == "─" * 10
    assert visible_width(rule(80, color=120)) == 80
    assert rule(0) == ""


def test_box_is_exactly_eighty_columns() -> None:
    lines = box("ARCHIVES", ["une ligne de contenu", ""], width=80)
    assert all(visible_width(line) == 80 for line in lines)
    assert lines[0].startswith("╔")
    assert lines[0].endswith("╗")
    assert lines[-1].startswith("╚")
    assert lines[-1].endswith("╝")
    assert any(line.startswith("╠") for line in lines)
    assert_fits(lines)


def test_box_truncates_long_title_and_colours() -> None:
    lines = box("T" * 200, width=30)
    assert all(visible_width(line) == 30 for line in lines)
    colored = box("TITRE", ["contenu"], width=40, color=120)
    assert all(visible_width(line) == 40 for line in colored)
    assert all(line.startswith("\x1b[") for line in colored)
    with pytest.raises(ValueError, match="at least"):
        box("x", width=3)


def test_table_fits_and_wraps() -> None:
    rows = [
        ("Santé & Vivant", "6 inventions"),
        ("Science Fondamentale", "6 inventions"),
    ]
    lines = table(["Salle", "Contenu"], rows, width=40)
    assert_fits(lines, 40)
    assert "Salle" in lines[0]
    assert any("Santé" in line for line in lines)
    assert any(line.startswith("─") for line in lines)


def test_table_wraps_long_cells() -> None:
    lines = table(["A", "B"], [("x" * 100, "y")], width=30)
    assert_fits(lines, 30)
    assert sum(1 for line in lines if "x" in line) > 3


def test_table_never_exceeds_narrow_width() -> None:
    lines = table(["A", "B"], [("long", "text")], width=5)
    assert_fits(lines, 5)


def test_table_empty_inputs() -> None:
    assert table([], []) == []
    lines = table(["A"], [], width=10)
    assert len(lines) == 2
    assert_fits(lines, 10)


def test_no_html_in_rendered_output() -> None:
    rendered = "\n".join(
        box("TITRE", ["contenu"], width=80)
        + table(["A", "B"], [("un", "deux")], width=80)
        + [rule(80)]
    )
    assert HTML_TAG.search(rendered) is None
