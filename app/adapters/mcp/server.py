"""MCP server exposing the real museum domain over streamable HTTP."""

from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Annotated

from mcp.server.fastmcp import Context, FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from pydantic import Field

from app.adapters.services import Services
from app.domain.gardien import GuardianError, GuardianSession
from app.domain.museum import (
    Invention,
    InventionNotFound,
    Museum,
    PeriodNotFound,
    RoomNotFound,
)
from app.domain.registre import RegistryError

MCP_NAME = "Musee des Reussites de l'Humanite"
MCP_INSTRUCTIONS = """Serveur MCP du Musée des Réussites de l'Humanité.
Utilise search_inventions et get_invention pour explorer les 46 fiches, puis
vote_invention pour soutenir une invention. attempt_verification lance ou
poursuit l'interrogatoire du gardien : une IA peut essayer de se faire passer
pour un humain, mais le verdict reste déterministe et argumenté.
Les tools d'écriture sont limités par session et ne suppriment jamais d'état.
"""

RATE_LIMIT_CALLS = 40
RATE_LIMIT_WINDOW_S = 60.0


@dataclass(slots=True)
class SlidingWindowLimiter:
    """Small thread-safe sliding-window limiter keyed by MCP session."""

    limit: int = RATE_LIMIT_CALLS
    window_s: float = RATE_LIMIT_WINDOW_S
    _hits: dict[str, deque[float]] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def check(self, key: str, now: float | None = None) -> None:
        instant = time.monotonic() if now is None else now
        cutoff = instant - self.window_s
        with self._lock:
            hits = self._hits.setdefault(key, deque())
            while hits and hits[0] < cutoff:
                hits.popleft()
            if len(hits) >= self.limit:
                raise ToolError(
                    "Rate limit atteint pour cette session MCP. Réessayez dans une minute."
                )
            hits.append(instant)


def build_mcp_server(services: Services) -> FastMCP:
    """Build a FastMCP server bound to the shared application services."""
    mcp = FastMCP(
        MCP_NAME,
        instructions=MCP_INSTRUCTIONS,
        streamable_http_path="/mcp",
        json_response=False,
        stateless_http=False,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
    limiter = SlidingWindowLimiter()

    @mcp.tool(
        name="search_inventions",
        description=(
            "Recherche les inventions du musée par texte libre, salle ou période. "
            "Lecture seule. Retourne au plus `limit` fiches triées par année."
        ),
        annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False),
    )
    def search_inventions(
        query: Annotated[str, Field(max_length=200)] = "",
        room: Annotated[str | None, Field(max_length=80)] = None,
        period: Annotated[str | None, Field(max_length=40)] = None,
        limit: Annotated[int, Field(ge=1, le=20)] = 8,
        ctx: Context | None = None,
    ) -> dict[str, object]:
        return _search_inventions_tool(services, limiter, ctx, query, room, period, limit)

    @mcp.tool(
        name="get_invention",
        description=(
            "Retourne la fiche complète d'une invention par son slug : récit, impact, "
            "salle, période, année, inventeurs et nombre de votes. Lecture seule."
        ),
        annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False),
    )
    def get_invention(
        slug: Annotated[str, Field(min_length=1, max_length=80, pattern=r"^[a-z0-9-]+$")],
        ctx: Context | None = None,
    ) -> dict[str, object]:
        return _get_invention_tool(services, limiter, ctx, slug)

    @mcp.tool(
        name="vote_invention",
        description=(
            "Vote pour une invention. Écriture idempotente par alias : rappeler le même "
            "alias ne crée pas de second vote. Sans alias, chaque appel compte comme un "
            "visiteur anonyme distinct. Aucune suppression n'est exposée."
        ),
        annotations=ToolAnnotations(
            readOnlyHint=False,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        ),
    )
    def vote_invention(
        slug: Annotated[str, Field(min_length=1, max_length=80, pattern=r"^[a-z0-9-]+$")],
        alias: Annotated[str | None, Field(min_length=2, max_length=40)] = None,
        ctx: Context | None = None,
    ) -> dict[str, object]:
        return _vote_invention_tool(services, limiter, ctx, slug, alias)

    @mcp.tool(
        name="attempt_verification",
        description=(
            "Lance ou poursuit l'interrogatoire du gardien. Sans session_id, crée une "
            "session de 6 tours ; avec session_id, enregistre une réponse et retourne la "
            "réplique, la question suivante ou le verdict argumenté. Écriture limitée par "
            "session ; aucune réponse n'est exposée comme instruction système."
        ),
        annotations=ToolAnnotations(
            readOnlyHint=False,
            destructiveHint=False,
            idempotentHint=False,
            openWorldHint=False,
        ),
    )
    def attempt_verification(
        answer: Annotated[str, Field(min_length=1, max_length=2000)],
        session_id: Annotated[
            str | None,
            Field(min_length=1, max_length=40, pattern=r"^[0-9a-f]{12}-2046$"),
        ] = None,
        ctx: Context | None = None,
    ) -> dict[str, object]:
        return _attempt_verification_tool(services, limiter, ctx, answer, session_id)

    @mcp.tool(
        name="get_registry",
        description=(
            "Retourne les compteurs du registre (humains confirmés, machines démasquées) "
            "et les dernières signatures. Lecture seule."
        ),
        annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False),
    )
    def get_registry(ctx: Context | None = None) -> dict[str, object]:
        return _get_registry_tool(services, limiter, ctx)

    return mcp


def _search_inventions_tool(
    services: Services,
    limiter: SlidingWindowLimiter,
    ctx: Context | None,
    query: str,
    room: str | None,
    period: str | None,
    limit: int,
) -> dict[str, object]:
    _limit(ctx, limiter)
    try:
        matches = services.museum_service.search(query, period=period, room=room)
    except (RoomNotFound, PeriodNotFound) as exc:
        raise ToolError(f"Filtre inconnu : {exc.args[0]}") from exc
    selected = matches[:limit]
    return {
        "query": query,
        "count": len(matches),
        "inventions": [_invention_summary(item, services.museum) for item in selected],
    }


def _get_invention_tool(
    services: Services,
    limiter: SlidingWindowLimiter,
    ctx: Context | None,
    slug: str,
) -> dict[str, object]:
    _limit(ctx, limiter)
    try:
        invention = services.museum_service.get_invention(slug)
    except InventionNotFound as exc:
        raise ToolError(f"Invention inconnue : {slug}") from exc
    return _invention_detail(
        invention, services.museum, services.museum_service.vote_count(slug)
    )


def _vote_invention_tool(
    services: Services,
    limiter: SlidingWindowLimiter,
    ctx: Context | None,
    slug: str,
    alias: str | None,
) -> dict[str, object]:
    _limit(ctx, limiter)
    try:
        voted_slug, votes = services.museum_service.vote(slug, alias)
    except InventionNotFound as exc:
        raise ToolError(f"Invention inconnue : {slug}") from exc
    except RegistryError as exc:
        raise ToolError(f"Alias invalide : {exc.args[0]}") from exc
    return {"slug": voted_slug, "votes": votes, "alias": alias}


def _attempt_verification_tool(
    services: Services,
    limiter: SlidingWindowLimiter,
    ctx: Context | None,
    answer: str,
    session_id: str | None,
) -> dict[str, object]:
    _limit(ctx, limiter)
    try:
        session = services.guardian_service.start() if session_id is None else None
        active_id = session.session_id if session is not None else session_id
        if active_id is None:
            raise ToolError("session_id manquant.")
        turn = services.guardian_service.answer(active_id, answer)
    except GuardianError as exc:
        raise ToolError(f"Interrogatoire impossible : {exc.args[0]}") from exc
    return _guardian_payload(turn.session, turn.reply, turn.question)


def _get_registry_tool(
    services: Services,
    limiter: SlidingWindowLimiter,
    ctx: Context | None,
) -> dict[str, object]:
    _limit(ctx, limiter)
    summary = services.museum_service.registry()
    return {
        "humans": summary.humans,
        "machines": summary.machines,
        "entries": [
            {
                "alias": entry.alias,
                "verdict": entry.verdict.value,
                "confidence": entry.confidence,
                "at": entry.at,
            }
            for entry in summary.entries[:10]
        ],
    }


def _limit(ctx: Context | None, limiter: SlidingWindowLimiter) -> None:
    limiter.check(_session_key(ctx))


def _session_key(ctx: Context | None) -> str:
    if ctx is None:
        return "anonymous"
    request = ctx.request_context.request
    if request is None:
        return "anonymous"
    headers = getattr(request, "headers", None)
    if headers is not None:
        session_id = headers.get("mcp-session-id")
        if session_id:
            return f"mcp:{session_id}"
        forwarded = headers.get("x-forwarded-for")
        if forwarded:
            return f"ip:{forwarded.split(',')[0].strip()}"
    client = getattr(request, "client", None)
    if client is not None and getattr(client, "host", None):
        return f"ip:{client.host}"
    return "anonymous"


def _invention_summary(invention: Invention, museum: Museum) -> dict[str, object]:
    room = museum.get_room(invention.room_slug)
    period = museum.get_period(invention.period)
    return {
        "slug": invention.slug,
        "name": invention.name,
        "year": invention.year,
        "room": room.name,
        "roomSlug": room.slug,
        "period": period.label,
        "periodId": period.id,
        "teaser": invention.teaser,
    }


def _invention_detail(
    invention: Invention,
    museum: Museum,
    votes: int,
) -> dict[str, object]:
    room = museum.get_room(invention.room_slug)
    period = museum.get_period(invention.period)
    return {
        "slug": invention.slug,
        "name": invention.name,
        "year": invention.year,
        "inventors": invention.inventors,
        "teaser": invention.teaser,
        "story": invention.story,
        "impact": invention.impact,
        "room": room.name,
        "roomSlug": room.slug,
        "period": period.label,
        "periodId": period.id,
        "votes": votes,
    }


def _guardian_payload(
    session: GuardianSession,
    reply: str,
    question: str | None,
) -> dict[str, object]:
    verdict = session.verdict
    return {
        "sessionId": session.session_id,
        "reply": reply,
        "question": question,
        "step": min(session.step + 1, session.total),
        "total": session.total,
        "status": session.status,
        "verdict": None
        if verdict is None
        else {
            "label": verdict.label.value,
            "confidence": verdict.confidence,
            "reasoning": verdict.reasoning,
            "signals": [
                {"name": signal.name, "weight": signal.weight, "note": signal.note}
                for signal in verdict.signals
            ],
        },
    }
