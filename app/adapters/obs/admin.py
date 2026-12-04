"""Basic-Auth protected error console and deliberate failure triggers."""

from __future__ import annotations

import base64
import hmac
import html
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, Response

from app.adapters.services import Services

ADMIN_REALM = 'Basic realm="Musee des Reussites", charset="UTF-8"'
COMPONENTS = ("http", "api", "terminal", "mcp", "domain", "db", "llm")
LEVELS = ("WARNING", "ERROR", "CRITICAL")
MAX_FILTER_LENGTH = 120
PANEL_CLOSE = "</div>"
TABLE_CLOSE = "</tbody></table>"
PRE_CLOSE = "</pre>"


def build_admin_router(services: Services) -> APIRouter:
    """Build the protected console; every dynamic value is escaped."""
    router = APIRouter(tags=["admin"])

    @router.get("/admin/erreurs")
    def errors_console(request: Request) -> Response:
        return _errors_console_response(services, request)

    @router.get(
        "/admin/boom",
        responses={500: {"description": "Erreur simulée pour la démonstration."}},
    )
    def boom(
        request: Request,
        kind: Literal["sql", "code", "llm", "http", "db"] = "code",
    ) -> Response:
        return _boom_response(services, request, kind)

    return router


def _errors_console_response(services: Services, request: Request) -> Response:
    if not _authorized(request, services):
        return _unauthorized()
    component = _param(request, "component")
    level = _param(request, "level")
    since = _param(request, "since")
    until = _param(request, "until")
    query = _param(request, "q")
    request_id = _param(request, "request_id")
    fingerprint = _param(request, "fingerprint")
    entry_id = _param(request, "entry")

    groups = services.obs.query_groups(
        component=component,
        level=level,
        since=since,
        until=until,
        text=query,
        limit=200,
    )
    request_rows = services.obs.query_request(request_id) if request_id else []
    occurrences = (
        services.obs.query_occurrences(fingerprint, limit=100) if fingerprint else []
    )
    entry = services.obs.get_entry(int(entry_id)) if entry_id and entry_id.isdigit() else None
    return HTMLResponse(
        _page(
            groups=groups,
            request_rows=request_rows,
            occurrences=occurrences,
            entry=entry,
            filters={
                "component": component or "",
                "level": level or "",
                "since": since or "",
                "until": until or "",
                "q": query or "",
                "request_id": request_id or "",
                "fingerprint": fingerprint or "",
            },
        ),
        headers={"X-Request-Id": _request_id(request)},
    )


def _boom_response(
    services: Services,
    request: Request,
    kind: Literal["sql", "code", "llm", "http", "db"],
) -> Response:
    if not _authorized(request, services):
        return _unauthorized()
    request_id = _request_id(request)
    if kind == "sql":
        services.db.simulate_query_failure()
    elif kind == "db":
        services.db.simulate_connection_failure()
    elif kind == "llm":
        services.obs.warning(
            component="llm",
            operation="llm:guardian_verdict",
            message="LLM guardian call failed; deterministic fallback engaged (admin demo)",
            exc=TimeoutError("simulated LLM timeout"),
            request_id=request_id,
        )
        return HTMLResponse(
            _message_page(
                "Erreur LLM simulée",
                "Un WARNING llm:guardian_verdict a été enregistré. "
                "Le fallback déterministe reste actif.",
                request_id,
            ),
            headers={"X-Request-Id": request_id},
        )
    elif kind == "http":
        raise HTTPException(500, "Erreur HTTP simulée par /admin/boom")
    elif kind == "code":
        raise RuntimeError("Erreur applicative simulée par /admin/boom")
    return HTMLResponse(
        _message_page(
            "Erreur déclenchée",
            f"Le déclencheur {html.escape(kind)} a été exécuté.",
            request_id,
        ),
        headers={"X-Request-Id": request_id},
    )


def _authorized(request: Request, services: Services) -> bool:
    header = request.headers.get("authorization", "")
    scheme, separator, encoded = header.partition(" ")
    if not separator or scheme.lower() != "basic" or not encoded:
        return False
    try:
        decoded = base64.b64decode(encoded, validate=True).decode("utf-8")
    except ValueError:
        return False
    user, separator, password = decoded.partition(":")
    if not separator:
        return False
    return hmac.compare_digest(user, services.settings.admin_user) and hmac.compare_digest(
        password, services.settings.admin_password
    )


def _unauthorized() -> Response:
    return HTMLResponse(
        _message_page(
            "Authentification requise",
            "Cette console est réservée à l'administrateur du musée.",
            "",
        ),
        status_code=401,
        headers={"WWW-Authenticate": ADMIN_REALM},
    )


def _param(request: Request, name: str) -> str | None:
    value = request.query_params.get(name)
    if value is None:
        return None
    cleaned = value.strip()[:MAX_FILTER_LENGTH]
    return cleaned or None


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "") or ""


def _page(
    *,
    groups,
    request_rows,
    occurrences,
    entry,
    filters: dict[str, str],
) -> str:
    body = [
        "<!doctype html>",
        '<html lang="fr">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        "<title>Erreurs · Musée des Réussites</title>",
        "<style>",
        ":root{color-scheme:dark;--bg:#080b11;--panel:#111a27;--line:#273449;"
        "--ink:#e8eef8;--muted:#93a4bb;--accent:#f0b35a;--bad:#ff7a7a}",
        "body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,sans-serif}",
        "main{max-width:1100px;margin:0 auto;padding:28px 20px 60px}",
        "h1,h2{line-height:1.2}h1{color:var(--accent)}a{color:#8fc7ff}",
        ".panel{background:var(--panel);border:1px solid var(--line);border-radius:12px;"
        "padding:16px;margin:16px 0;overflow:auto}",
        "form{display:flex;flex-wrap:wrap;gap:8px;align-items:end}",
        "label{display:grid;gap:4px;color:var(--muted);font-size:.85rem}",
        "input,select,button{background:#0b1420;color:var(--ink);border:1px solid var(--line);"
        "border-radius:7px;padding:7px 9px}button{cursor:pointer}",
        "table{border-collapse:collapse;width:100%;font-size:.9rem}",
        "th,td{border-bottom:1px solid var(--line);padding:8px;text-align:left;vertical-align:top}",
        "th{color:var(--muted);font-weight:600}.muted{color:var(--muted)}",
        ".pill{display:inline-block;border:1px solid var(--line);border-radius:99px;"
        "padding:1px 8px;font-size:.78rem}.bad{color:var(--bad)}",
        "pre{white-space:pre-wrap;word-break:break-word;background:#070d16;padding:12px;"
        "border-radius:8px;border:1px solid var(--line)}",
        "</style>",
        "</head>",
        "<body><main>",
        "<h1>Console des erreurs</h1>",
        '<p class="muted">Vue groupée par empreinte. Les secrets sont expurgés avant écriture.</p>',
        '<div class="panel"><form method="get" action="/admin/erreurs">',
        _field("component", "Composant", filters["component"], COMPONENTS),
        _field("level", "Niveau", filters["level"], LEVELS),
        _text_field("since", "Depuis (ISO)", filters["since"]),
        _text_field("until", "Jusqu'à (ISO)", filters["until"]),
        _text_field("q", "Recherche", filters["q"]),
        _text_field("request_id", "Request id", filters["request_id"]),
        '<button type="submit">Filtrer</button>',
        '<a href="/admin/erreurs">Réinitialiser</a>',
        "</form></div>",
    ]
    if filters["request_id"]:
        body.extend(
            (
                '<div class="panel"><h2>Requête '
                + _e(filters["request_id"])
                + "</h2>",
                _rows_table(request_rows, empty="Aucune entrée pour ce request-id."),
                PANEL_CLOSE,
            )
        )
    if entry is not None:
        body.extend(
            (
                '<div class="panel"><h2>Entrée #' + str(entry["id"]) + "</h2>",
                _entry_detail(entry),
                PANEL_CLOSE,
            )
        )
    if filters["fingerprint"]:
        body.extend(
            (
                '<div class="panel"><h2>Occurrences de l\'empreinte</h2>',
                _rows_table(occurrences, empty="Aucune occurrence."),
                PANEL_CLOSE,
            )
        )
    body.append('<div class="panel"><h2>Groupes récents</h2>')
    if groups:
        body.append(
            "<table><thead><tr><th>Occurrences</th><th>Première</th><th>Dernière</th>"
            "<th>Composant</th><th>Niveau</th><th>Message</th><th>Empreinte</th></tr></thead><tbody>"
        )
        for group in groups:
            fingerprint = _e(str(group["fingerprint"]))
            body.append(
                "<tr>"
                f"<td>{int(group['occurrences'])}</td>"
                f"<td>{_e(str(group['first_seen']))}</td>"
                f"<td>{_e(str(group['last_seen']))}</td>"
                f"<td>{_e(str(group['component']))}</td>"
                f"<td>{_e(str(group['level']))}</td>"
                f"<td>{_e(str(group['message']))}</td>"
                f'<td><a href="/admin/erreurs?fingerprint={fingerprint}">{fingerprint}</a></td>'
                "</tr>"
            )
        body.extend((TABLE_CLOSE, PANEL_CLOSE))
    else:
        body.extend(('<p class="muted">Aucune erreur enregistrée.</p>', PANEL_CLOSE))
    body.append(
        '<div class="panel"><h2>Déclencher une erreur de démonstration</h2>'
        '<p class="muted">Chaque lien produit un vrai signal dans error_log.</p>'
        '<p><a href="/admin/boom?kind=sql">sql</a> · '
        '<a href="/admin/boom?kind=db">db</a> · '
        '<a href="/admin/boom?kind=code">code</a> · '
        '<a href="/admin/boom?kind=http">http</a> · '
        '<a href="/admin/boom?kind=llm">llm</a></p></div>'
    )
    body.append("</main></body></html>")
    return "\n".join(body)


def _field(name: str, label: str, value: str, options) -> str:
    choices = ['<option value="">Tous</option>']
    for option in options:
        selected = " selected" if value == option else ""
        choices.append(f'<option value="{_e(option)}"{selected}>{_e(option)}</option>')
    return (
        f'<label>{_e(label)}<select name="{_e(name)}">'
        + "".join(choices)
        + "</select></label>"
    )


def _text_field(name: str, label: str, value: str) -> str:
    return (
        f'<label>{_e(label)}<input name="{_e(name)}" value="{_e(value)}" '
        'autocomplete="off"></label>'
    )


def _rows_table(rows, *, empty: str) -> str:
    if not rows:
        return f'<p class="muted">{_e(empty)}</p>'
    parts = [
        "<table><thead><tr><th>Id</th><th>Date</th><th>Niveau</th>"
        + "<th>Composant</th><th>Opération</th><th>Message</th>"
        + "<th>Request id</th><th>Empreinte</th></tr></thead><tbody>"
    ]
    for row in rows:
        entry_id = int(row["id"])
        fingerprint = _e(str(row["fingerprint"]))
        parts.append(
            "<tr>"
            f'<td><a href="/admin/erreurs?entry={entry_id}">{entry_id}</a></td>'
            f"<td>{_e(str(row['ts']))}</td>"
            f"<td>{_e(str(row['level']))}</td>"
            f"<td>{_e(str(row['component']))}</td>"
            f"<td>{_e(str(row['operation']))}</td>"
            f"<td>{_e(str(row['message']))}</td>"
            f"<td>{_e(str(row['request_id'] or ''))}</td>"
            f'<td><a href="/admin/erreurs?fingerprint={fingerprint}">{fingerprint}</a></td>'
            "</tr>"
        )
    parts.append(TABLE_CLOSE)
    return "".join(parts)


def _entry_detail(row) -> str:
    parts = [
        "<table><tbody>",
        _kv("Date", row["ts"]),
        _kv("Niveau", row["level"]),
        _kv("Composant", row["component"]),
        _kv("Opération", row["operation"]),
        _kv("Message", row["message"]),
        _kv("Exception", row["exc_type"]),
        _kv("Message exception", row["exc_message"]),
        _kv("Request id", row["request_id"]),
        _kv("Client", row["client_kind"]),
        _kv("Statut HTTP", row["http_status"]),
        _kv("Durée (ms)", row["duration_ms"]),
        _kv("Empreinte", row["fingerprint"]),
        TABLE_CLOSE,
    ]
    if row["sql"]:
        parts.append("<h3>SQL</h3><pre>" + _e(str(row["sql"])) + PRE_CLOSE)
    if row["context"]:
        parts.append("<h3>Contexte</h3><pre>" + _e(str(row["context"])) + PRE_CLOSE)
    if row["stacktrace"]:
        parts.append("<h3>Traceback</h3><pre>" + _e(str(row["stacktrace"])) + PRE_CLOSE)
    return "".join(parts)


def _kv(label: str, value) -> str:
    return f"<tr><th>{_e(label)}</th><td>{_e('' if value is None else str(value))}</td></tr>"


def _message_page(title: str, message: str, request_id: str) -> str:
    return (
        "<!doctype html><html lang=\"fr\"><head><meta charset=\"utf-8\">"
        f"<title>{_e(title)}</title></head><body style=\"font-family:system-ui;"
        "max-width:760px;margin:40px auto;padding:0 20px\">"
        f"<h1>{_e(title)}</h1><p>{_e(message)}</p>"
        f'<p><a href="/admin/erreurs">Console des erreurs</a></p>'
        f"<p class=\"muted\">request-id : {_e(request_id)}</p></body></html>"
    )


def _e(value: str) -> str:
    return html.escape(str(value), quote=True)
