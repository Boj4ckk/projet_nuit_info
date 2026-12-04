"""Terminal rendering primitives: 80 columns, UTF-8 and ANSI colours."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Sequence

TERMINAL_WIDTH = 80
RESET = "\x1b[0m"
BOLD = "\x1b[1m"
ANSI_PATTERN = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
COLUMN_GAP = " │ "
HEADER_GAP = "─┼─"
MIN_COLUMN_WIDTH = 3
MAX_COLUMN_WIDTH = 28


def ansi(text: str, code: int | str, *, bold: bool = False) -> str:
    """Wrap text in an ANSI colour, using 256-colour codes for integers."""
    prefix = f"\x1b[38;5;{code}m" if isinstance(code, int) else f"\x1b[{code}m"
    if bold:
        prefix = f"{BOLD}{prefix}"
    return f"{prefix}{text}{RESET}"


def visible_width(text: str) -> int:
    """Return the printed width of text, ignoring ANSI sequences."""
    return _visible_width(_strip_ansi(text))


def _strip_ansi(text: str) -> str:
    return ANSI_PATTERN.sub("", text)


def _visible_width(text: str) -> int:
    width = 0
    for char in text:
        width += _char_width(char)
    return width


def _char_width(char: str) -> int:
    if unicodedata.combining(char):
        return 0
    if unicodedata.category(char).startswith("C"):
        return 0
    if unicodedata.east_asian_width(char) in ("W", "F"):
        return 2
    return 1


def truncate(text: str, width: int) -> str:
    """Truncate text to a visible width, preserving ANSI sequences."""
    if width <= 0:
        return ""
    result: list[str] = []
    used = 0
    had_ansi = False
    for is_ansi, token in _iter_tokens(text):
        if is_ansi:
            result.append(token)
            had_ansi = True
            continue
        token_width = _char_width(token)
        if used + token_width > width:
            break
        result.append(token)
        used += token_width
    rendered = "".join(result)
    if had_ansi and not rendered.endswith(RESET):
        rendered += RESET
    return rendered


def pad(text: str, width: int, *, align: str = "left") -> str:
    """Pad or truncate text to exactly the requested visible width."""
    clipped = truncate(text, width)
    missing = max(0, width - visible_width(clipped))
    if align == "right":
        return " " * missing + clipped
    if align == "center":
        left = missing // 2
        return " " * left + clipped + " " * (missing - left)
    return clipped + " " * missing


def wrap(text: str, width: int = TERMINAL_WIDTH) -> list[str]:
    """Wrap text to a visible width while preserving ANSI sequences."""
    if width < 1:
        raise ValueError("wrap width must be positive")
    buffer = _LineBuffer(width)
    for is_ansi, token in _iter_tokens(text):
        if is_ansi:
            buffer.current.append(token)
        elif token == "\n":
            buffer.flush()
        elif token == " ":
            buffer.push_space()
        else:
            buffer.push_token(token)
    if buffer.current or not buffer.lines:
        buffer.flush()
    return list(buffer.lines)


class _LineBuffer:
    """Mutable wrapping state for a single visible line."""

    __slots__ = ("current", "current_width", "last_space", "lines", "width")

    def __init__(self, width: int) -> None:
        self.width = width
        self.lines: list[str] = []
        self.current: list[str] = []
        self.current_width = 0
        self.last_space: int | None = None

    def flush(self) -> None:
        self.lines.append(_finish_line("".join(self.current)))
        self.current = []
        self.current_width = 0
        self.last_space = None

    def push_space(self) -> None:
        if self.current_width == 0:
            return
        self.current.append(" ")
        self.current_width += 1
        self.last_space = len(self.current) - 1
        if self.current_width <= self.width:
            return
        _split_at_space(self.lines, self.current, self.last_space)
        self.current = _remainder(self.current, self.last_space)
        self.current_width = _visible_width(_strip_ansi("".join(self.current)))
        self.last_space = None

    def push_token(self, token: str) -> None:
        token_width = _char_width(token)
        if self.current_width + token_width > self.width and self.current_width > 0:
            self._break_line()
        self.current.append(token)
        self.current_width += token_width

    def _break_line(self) -> None:
        if self.last_space is None:
            self.flush()
            return
        head = self.current[: self.last_space]
        tail = self.current[self.last_space + 1 :]
        self.lines.append(_finish_line("".join(head)))
        self.current = tail
        self.current_width = _visible_width(_strip_ansi("".join(self.current)))
        self.last_space = None


def _split_at_space(lines: list[str], current: list[str], index: int) -> None:
    lines.append(_finish_line("".join(current[:index])))


def _finish_line(line: str) -> str:
    stripped = line.rstrip(" ")
    if "\x1b[" in stripped and not stripped.endswith(RESET):
        return stripped + RESET
    return stripped


def _remainder(current: list[str], index: int) -> list[str]:
    return current[index + 1 :]


def rule(
    width: int = TERMINAL_WIDTH,
    char: str = "─",
    *,
    color: int | str | None = None,
) -> str:
    """Return a horizontal rule of exactly the requested width."""
    if width < 1:
        return ""
    rendered = char[:1] * width
    if color is not None:
        rendered = ansi(rendered, color)
    return rendered


def box(
    title: str,
    lines: Iterable[str] = (),
    width: int = TERMINAL_WIDTH,
    *,
    color: int | str | None = None,
) -> list[str]:
    """Return a double-line box with a title and optional wrapped content."""
    if width < 4:
        raise ValueError("box width must be at least 4")
    inner = width - 2
    content_width = width - 4
    top = "╔" + "═" * inner + "╗"
    bottom = "╚" + "═" * inner + "╝"
    separator = "╠" + "═" * inner + "╣"
    rendered: list[str] = [top, "║ " + pad(title, content_width) + " ║"]
    content = [line for raw in lines for line in wrap(raw, content_width)]
    if content:
        rendered.append(separator)
        for line in content:
            rendered.append("║ " + pad(line, content_width) + " ║")
    rendered.append(bottom)
    if color is not None:
        return [ansi(line, color) for line in rendered]
    return rendered


def table(
    headers: Sequence[str],
    rows: Iterable[Sequence[str]],
    width: int = TERMINAL_WIDTH,
    *,
    color: int | str | None = None,
) -> list[str]:
    """Render a wrapped table whose visible width never exceeds the limit."""
    if not headers:
        return []
    materialized = [tuple(str(cell) for cell in row) for row in rows]
    widths = _column_widths(headers, materialized, width)
    header_line = COLUMN_GAP.join(
        pad(header, column_width) for header, column_width in zip(headers, widths, strict=True)
    )
    separator = HEADER_GAP.join("─" * column_width for column_width in widths)
    rendered = [header_line, separator]
    for row in materialized:
        rendered.extend(_render_row(row, widths))
    if color is not None:
        rendered = [ansi(line, color) if line else line for line in rendered]
    return [truncate(line, width) for line in rendered]


def _column_widths(
    headers: Sequence[str],
    rows: Sequence[Sequence[str]],
    width: int,
) -> list[int]:
    widths = [max(MIN_COLUMN_WIDTH, visible_width(header)) for header in headers]
    for row in rows:
        for index, cell in enumerate(row[: len(widths)]):
            widths[index] = max(widths[index], min(MAX_COLUMN_WIDTH, visible_width(cell)))
    gaps = len(widths) * len(COLUMN_GAP) - len(COLUMN_GAP)
    while sum(widths) + gaps > width:
        widest = max(range(len(widths)), key=widths.__getitem__)
        if widths[widest] <= 1:
            break
        widths[widest] -= 1
    return widths


def _render_row(row: Sequence[str], widths: Sequence[int]) -> list[str]:
    cells = [wrap(cell, column_width) for cell, column_width in zip(row, widths, strict=False)]
    height = max((len(cell) for cell in cells), default=1)
    lines: list[str] = []
    for line_index in range(height):
        parts: list[str] = []
        for column_index, column_width in enumerate(widths):
            cell = cells[column_index] if column_index < len(cells) else []
            value = cell[line_index] if line_index < len(cell) else ""
            parts.append(pad(value, column_width))
        lines.append(COLUMN_GAP.join(parts))
    return lines


def _iter_tokens(text: str) -> Iterable[tuple[bool, str]]:
    position = 0
    for match in ANSI_PATTERN.finditer(text):
        if match.start() > position:
            for char in text[position : match.start()]:
                yield False, char
        yield True, match.group()
        position = match.end()
    for char in text[position:]:
        yield False, char
