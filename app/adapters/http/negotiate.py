"""Content negotiation between curl-like clients and browsers."""

from __future__ import annotations

import re

from fastapi import Request, Response

from app.adapters.obs.logger import ClientKind

TERMINAL_USER_AGENT = re.compile(r"curl|wget|httpie|libcurl", re.IGNORECASE)
VARY_VALUE = "Accept, User-Agent"


def is_terminal_client(request: Request) -> bool:
    """Return True when the request must receive plain text."""
    accept = request.headers.get("accept", "")
    user_agent = request.headers.get("user-agent", "")
    return "text/html" not in accept.lower() or TERMINAL_USER_AGENT.search(user_agent) is not None


def wants_html(request: Request) -> bool:
    """Return True when the request is from a browser."""
    return not is_terminal_client(request)


def client_kind(request: Request) -> ClientKind:
    """Classify the caller for observability."""
    if request.url.path.startswith("/mcp"):
        return "mcp"
    return "curl" if is_terminal_client(request) else "browser"


def apply_vary(response: Response) -> Response:
    """Attach the negotiation Vary header to a response."""
    response.headers["Vary"] = VARY_VALUE
    return response
