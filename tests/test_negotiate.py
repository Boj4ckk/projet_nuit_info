from __future__ import annotations

import pytest
from app.adapters.http.negotiate import (
    VARY_VALUE,
    apply_vary,
    client_kind,
    is_terminal_client,
    wants_html,
)
from starlette.requests import Request
from starlette.responses import Response


def make_request(
    *,
    path: str = "/",
    accept: str | None = "text/html",
    user_agent: str | None = "Mozilla/5.0",
) -> Request:
    headers: list[tuple[bytes, bytes]] = []
    if accept is not None:
        headers.append((b"accept", accept.encode("latin-1")))
    if user_agent is not None:
        headers.append((b"user-agent", user_agent.encode("latin-1")))
    return Request(
        {
            "type": "http",
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": path,
            "raw_path": path.encode("latin-1"),
            "query_string": b"",
            "headers": headers,
            "server": ("testserver", 80),
            "client": ("127.0.0.1", 12345),
        }
    )


def test_html_accept_from_browser_wants_html() -> None:
    request = make_request(accept="text/html,application/xhtml+xml")

    assert is_terminal_client(request) is False
    assert wants_html(request) is True
    assert client_kind(request) == "browser"


def test_missing_accept_header_is_terminal() -> None:
    request = make_request(accept=None)

    assert is_terminal_client(request) is True
    assert wants_html(request) is False
    assert client_kind(request) == "curl"


def test_json_accept_is_terminal() -> None:
    request = make_request(accept="application/json")

    assert is_terminal_client(request) is True
    assert client_kind(request) == "curl"


@pytest.mark.parametrize("user_agent", ["curl/8.5.0", "Wget/1.21", "HTTPie/3.2", "libcurl-agent"])
def test_terminal_user_agents_force_text_even_with_html_accept(user_agent: str) -> None:
    request = make_request(accept="text/html", user_agent=user_agent)

    assert is_terminal_client(request) is True
    assert wants_html(request) is False
    assert client_kind(request) == "curl"


def test_mcp_path_is_classified_before_browser_detection() -> None:
    request = make_request(path="/mcp", accept="text/html", user_agent="Mozilla/5.0")

    assert client_kind(request) == "mcp"


def test_apply_vary_sets_shared_header() -> None:
    response = apply_vary(Response())

    assert response.headers["vary"] == VARY_VALUE
    assert VARY_VALUE == "Accept, User-Agent"
