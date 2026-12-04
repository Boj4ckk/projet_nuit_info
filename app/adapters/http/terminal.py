"""Negotiated terminal screens for curl, with browser fallbacks on the same URLs."""

from __future__ import annotations

from collections.abc import Iterable
from urllib.parse import parse_qs

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, Response

from app.adapters.http import html_fallback
from app.adapters.http.negotiate import is_terminal_client
from app.adapters.obs.logger import get_request_id
from app.adapters.render.text import (
    TERMINAL_WIDTH,
    ansi,
    box,
    table,
    truncate,
    wrap,
)
from app.adapters.services import Services
from app.domain.gardien import (
    GuardianAnswerError,
    GuardianError,
    GuardianSession,
    GuardianSessionClosed,
    GuardianSessionNotFound,
)
from app.domain.museum import (
    Invention,
    InventionNotFound,
    Period,
    PeriodNotFound,
    Room,
    RoomNotFound,
)
from app.domain.registre import RegistrySummary

VERIFICATION_COLOR = 214
REGISTRY_COLOR = 183


def build_terminal_router(services: Services) -> APIRouter:
    """Build the text-first routes; browsers receive the fallback pages."""
    router = APIRouter(tags=["terminal"])

    @router.get("/salles")
    def rooms_screen(request: Request) -> Response:
        return _rooms_response(services, request)

    @router.get(
        "/invention/{slug}",
        responses={404: {"description": "Pièce introuvable."}},
    )
    def invention_screen(slug: str, request: Request) -> Response:
        return _invention_response(services, slug, request)

    @router.get("/registre")
    def registry_screen(request: Request) -> Response:
        return _registry_response(services, request)

    @router.get("/verification")
    def verification_start(request: Request) -> Response:
        return _verification_start_response(services, request)

    @router.get("/verification/{session_id}")
    def verification_status(session_id: str, request: Request) -> Response:
        return _verification_status_response(services, session_id, request)

    @router.post(
        "/verification/{session_id}",
        responses={422: {"description": "Réponse vide ou invalide."}},
    )
    async def verification_answer(session_id: str, request: Request) -> Response:
        return await _verification_answer_response(services, session_id, request)

    return router


def _rooms_response(services: Services, request: Request) -> Response:
    if is_terminal_client(request):
        return _text(render_rooms(services, _request_id(request)))
    return HTMLResponse(html_fallback.render_rooms(services.museum, _request_id(request)))


def _invention_response(services: Services, slug: str, request: Request) -> Response:
    try:
        invention = services.museum_service.get_invention(slug)
        room = services.museum.get_room(invention.room_slug)
        period = services.museum.get_period(invention.period)
    except (InventionNotFound, RoomNotFound, PeriodNotFound) as exc:
        raise HTTPException(404, f"Pièce introuvable : {slug}") from exc
    votes = services.db.vote_count(invention.slug)
    if is_terminal_client(request):
        return _text(
            render_invention(
                invention,
                room,
                period,
                votes,
                _base_url(request),
                _request_id(request),
            )
        )
    return HTMLResponse(
        html_fallback.render_invention(invention, room, period, votes, _request_id(request))
    )


def _registry_response(services: Services, request: Request) -> Response:
    summary = services.museum_service.registry()
    if is_terminal_client(request):
        return _text(render_registry(services, summary, _request_id(request)))
    return HTMLResponse(html_fallback.render_registry(summary, _request_id(request)))


def _verification_start_response(services: Services, request: Request) -> Response:
    session = services.guardian_service.start()
    if is_terminal_client(request):
        return _text(render_verification(session, _base_url(request), _request_id(request)))
    return HTMLResponse(html_fallback.render_verification(session, _request_id(request)))


def _verification_status_response(
    services: Services,
    session_id: str,
    request: Request,
) -> Response:
    try:
        session = services.guardian_service.get(session_id)
    except GuardianError as exc:
        raise _guardian_http_error(exc) from exc
    if is_terminal_client(request):
        return _text(render_verification(session, _base_url(request), _request_id(request)))
    return HTMLResponse(html_fallback.render_verification(session, _request_id(request)))


async def _verification_answer_response(
    services: Services,
    session_id: str,
    request: Request,
) -> Response:
    body = (await request.body()).decode("utf-8", errors="replace")
    values = parse_qs(body, keep_blank_values=True)
    answer = values.get("r", [""])[0]
    if not answer.strip():
        raise HTTPException(422, "La réponse est vide.")
    try:
        turn = services.guardian_service.answer(session_id, answer)
    except GuardianError as exc:
        raise _guardian_http_error(exc) from exc
    if is_terminal_client(request):
        return _text(
            render_verification(
                turn.session,
                _base_url(request),
                _request_id(request),
                reply=turn.reply,
            )
        )
    return HTMLResponse(
        html_fallback.render_verification(
            turn.session, _request_id(request), reply=turn.reply
        )
    )


def render_root(services: Services, request_id: str) -> str:
    """Render the mandatory three-line pitch and the command list."""
    lines = box(services.museum.title, width=TERMINAL_WIDTH, color=VERIFICATION_COLOR)
    lines.append("")
    for pitch_line in services.museum.pitch:
        lines.extend(wrap(pitch_line, TERMINAL_WIDTH))
    lines.extend(
        (
            "",
            "Commandes : /salles  /registre  /verification",
            f"request-id : {request_id}",
        )
    )
    return _join(lines)


def render_rooms(services: Services, request_id: str) -> str:
    """Render the eight thematic rooms and the four-period spine."""
    lines = box("LES HUIT SALLES", width=TERMINAL_WIDTH, color=VERIFICATION_COLOR)
    lines.append("")
    rows = [
        (
            ansi(f"{room.glyph} {_safe(room.name)}", room.ansi, bold=True),
            _safe(room.tagline),
            str(len(room.inventions)),
        )
        for room in services.museum.rooms
    ]
    lines.extend(table(("Salle", "Proposition", "Pièces"), rows, width=TERMINAL_WIDTH))
    lines.append("")
    periods = " · ".join(
        f"{_safe(period.label)} {_safe(period.range)}" for period in services.museum.periods
    )
    lines.extend(wrap(f"Périodes : {periods}", TERMINAL_WIDTH))
    lines.extend(
        (
            "",
            "Une pièce : /invention/{slug} · Registre : /registre",
            f"request-id : {request_id}",
        )
    )
    return _join(lines)


def render_invention(
    invention: Invention,
    room: Room,
    period: Period,
    votes: int,
    base_url: str,
    request_id: str,
) -> str:
    """Render one invention with its real story, impact and vote tally."""
    content = [
        f"Année {invention.year} · {_safe(period.label)} ({_safe(period.range)})",
        f"Salle : {_safe(room.name)}",
        f"Inventeurs : {_safe(invention.inventors)}",
        "",
        "RÉCIT",
        _safe(invention.story),
        "",
        "IMPACT",
        _safe(invention.impact),
        "",
        f"Votes : {votes}",
        "",
        f"Voter : curl -sL -X POST {base_url}/api/inventions/{invention.slug}/vote",
    ]
    lines = box(
        f"{room.glyph} {_safe(invention.name)}",
        content,
        width=TERMINAL_WIDTH,
        color=room.ansi,
    )
    lines.extend(
        (
            "",
            "Retour : /salles · /registre · /verification",
            f"request-id : {request_id}",
        )
    )
    return _join(lines)


def render_registry(
    services: Services,
    summary: RegistrySummary,
    request_id: str,
) -> str:
    """Render human/machine counts, signatures and the vote leaderboard."""
    lines = box(
        "REGISTRE DES VISITEURS",
        [
            f"Humains confirmés : {summary.humans}",
            f"Machines démasquées : {summary.machines}",
        ],
        width=TERMINAL_WIDTH,
        color=REGISTRY_COLOR,
    )
    lines.append("")
    if summary.entries:
        rows = [
            (
                _safe(entry.alias),
                html_fallback.VERDICT_LABELS[entry.verdict.value],
                f"{entry.confidence:.2f}",
                entry.at[:19].replace("T", " "),
            )
            for entry in summary.entries[:10]
        ]
        lines.extend(
            table(("Alias", "Verdict", "Confiance", "Date"), rows, width=TERMINAL_WIDTH)
        )
    else:
        lines.append("Le registre est encore vide. Signez : /verification")
    lines.append("")
    lines.append("PALMARÈS DES VOTES")
    top = services.db.top_voted(5)
    if top:
        vote_rows = [
            (
                _safe(str(row["invention_slug"])),
                _invention_name(services, str(row["invention_slug"])),
                str(int(row["votes"])),
            )
            for row in top
        ]
        lines.extend(table(("Invention", "Nom", "Votes"), vote_rows, width=TERMINAL_WIDTH))
    else:
        lines.append("Aucun vote pour l'instant.")
    lines.extend(
        (
            "",
            "Signer : /verification · Accueil : /",
            f"request-id : {request_id}",
        )
    )
    return _join(lines)


def render_verification(
    session: GuardianSession,
    base_url: str,
    request_id: str,
    *,
    reply: str | None = None,
) -> str:
    """Render the interrogation start, next question or final verdict."""
    lines = box(
        "ARCHIVES DU MUSÉE · POSTE DE VÉRIFICATION 7",
        [f"session {session.session_id}"],
        width=TERMINAL_WIDTH,
        color=VERIFICATION_COLOR,
    )
    lines.append("")
    if reply:
        lines.extend(_indent(wrap(_safe(reply), 76), "  "))
        lines.append("")
    elif session.step == 0:
        lines.extend(
            _indent(wrap("Encore un qui veut signer le registre. Asseyez-vous.", 76), "  ")
        )
        lines.append("")
    if session.status == "active":
        number = min(session.step + 1, session.total)
        lines.extend(
            _indent(
                wrap(f"Question {number}/{session.total} — {_safe(session.question or '')}", 76),
                "  ",
            )
        )
        lines.extend(
            (
                "",
                '  > curl -sL -d "r=VOTRE RÉPONSE" \\',
                truncate(f"    {base_url}/verification/{session.session_id}", 76),
            )
        )
    elif session.verdict is not None:
        verdict = session.verdict
        lines.extend(
            box(
                "VERDICT",
                [
                    f"{html_fallback.VERDICT_LABELS[verdict.label.value]} "
                    f"· confiance {int(verdict.confidence * 100)} %",
                    _safe(verdict.reasoning),
                ],
                width=TERMINAL_WIDTH,
                color=VERIFICATION_COLOR,
            )
        )
        lines.append("")
        signal_rows = [
            (signal.name, f"{signal.weight:+.2f}", signal.note)
            for signal in verdict.signals
        ]
        lines.extend(
            table(("Signal", "Poids", "Note"), signal_rows, width=TERMINAL_WIDTH)
        )
        lines.append("")
        lines.append("Le registre a été mis à jour : /registre")
    else:
        lines.append("Cet interrogatoire a été abandonné. /verification pour recommencer.")
    lines.append("")
    lines.append(f"request-id : {request_id}")
    return _join(lines)


def _invention_name(services: Services, slug: str) -> str:
    try:
        return _safe(services.museum.get_invention(slug).name)
    except InventionNotFound:
        return _safe(slug)


def _guardian_http_error(exc: GuardianError) -> HTTPException:
    if isinstance(exc, GuardianSessionNotFound):
        return HTTPException(404, "Session de vérification introuvable.")
    if isinstance(exc, GuardianSessionClosed):
        return HTTPException(409, "Cet interrogatoire est déjà terminé.")
    if isinstance(exc, GuardianAnswerError):
        return HTTPException(422, "Réponse invalide.")
    return HTTPException(400, "Le gardien n'a pas pu traiter la réponse.")


def _indent(lines: Iterable[str], prefix: str) -> list[str]:
    return [f"{prefix}{line}" for line in lines]


def _safe(text: str) -> str:
    # Dynamic text must never become an HTML tag on the terminal side.
    return text.replace("<", "‹").replace(">", "›").replace("\x1b", "")


def _join(lines: Iterable[str]) -> str:
    return "\n".join(truncate(line, TERMINAL_WIDTH) for line in lines)


def _text(body: str) -> PlainTextResponse:
    return PlainTextResponse(body)


def _request_id(request: Request) -> str:
    return get_request_id() or getattr(request.state, "request_id", "")


def _base_url(request: Request) -> str:
    return str(request.base_url).rstrip("/")
