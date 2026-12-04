"""Minimal server-rendered HTML used when the Three.js build is absent."""

from __future__ import annotations

import html
from collections.abc import Iterable

from app.domain.gardien import GuardianSession
from app.domain.museum import Invention, Museum, Period, Room
from app.domain.registre import RegistrySummary

DEFAULT_ACCENT = "#22d3ee"
VERDICT_LABELS = {
    "human": "humain confirmé",
    "machine": "machine démasquée",
    "uncertain": "incertain",
}


def _shell(title: str, body: str, request_id: str, accent: str = DEFAULT_ACCENT) -> str:
    safe_title = html.escape(title)
    safe_accent = html.escape(accent)
    safe_request = html.escape(request_id)
    return f"""<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{safe_title} · Musée des Réussites</title>
<style>
:root {{
  color-scheme: dark;
  --bg: #06090f;
  --panel: #0e1624;
  --panel-2: #131f31;
  --ink: #e8eef7;
  --muted: #93a4bb;
  --line: #24344b;
  --accent: {safe_accent};
}}
* {{ box-sizing: border-box; }}
body {{
  margin: 0;
  min-height: 100vh;
  font-family: ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif;
  color: var(--ink);
  background:
    radial-gradient(1100px 600px at 12% -10%, color-mix(in srgb, var(--accent) 18%, transparent), transparent 65%),
    radial-gradient(900px 500px at 100% 0%, #1d2b45 0%, transparent 55%),
    var(--bg);
}}
a {{ color: var(--accent); text-decoration: none; }}
a:hover {{ text-decoration: underline; }}
header {{
  display: flex; flex-wrap: wrap; gap: 1rem; align-items: center; justify-content: space-between;
  padding: 1rem clamp(1rem, 4vw, 3rem); border-bottom: 1px solid var(--line);
  background: rgba(6, 9, 15, .72); backdrop-filter: blur(10px); position: sticky; top: 0; z-index: 5;
}}
.brand {{ font-weight: 700; letter-spacing: .04em; text-transform: uppercase; font-size: .82rem; }}
nav {{ display: flex; flex-wrap: wrap; gap: 1rem; font-size: .9rem; }}
main {{ width: min(1120px, 100%); margin: 0 auto; padding: clamp(1.2rem, 4vw, 3rem); }}
h1 {{ font-size: clamp(2rem, 5vw, 3.6rem); line-height: 1.05; margin: 0 0 1rem; letter-spacing: -.03em; }}
h2 {{ margin: 2.2rem 0 .8rem; font-size: 1.35rem; }}
h3 {{ margin: 1.6rem 0 .5rem; }}
p {{ line-height: 1.65; color: var(--muted); }}
.hero {{ padding: clamp(1rem, 3vw, 2rem) 0 1rem; }}
.pitch p {{ font-size: clamp(1.02rem, 2vw, 1.25rem); color: var(--ink); max-width: 70ch; }}
.grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 1rem; }}
.card {{
  display: block; padding: 1.1rem; border: 1px solid var(--line); border-left: 4px solid var(--accent);
  border-radius: 14px; background: linear-gradient(145deg, var(--panel), var(--panel-2));
  color: var(--ink); min-height: 150px;
}}
.card:hover {{ text-decoration: none; transform: translateY(-2px); border-color: var(--accent); }}
.glyph {{ font-size: 1.6rem; color: var(--accent); }}
.tagline {{ color: var(--ink); font-weight: 600; margin: .4rem 0; }}
.muted {{ color: var(--muted); }}
.small {{ font-size: .85rem; }}
.badge {{
  display: inline-block; padding: .15rem .55rem; border-radius: 999px; font-size: .78rem;
  border: 1px solid var(--line); background: #0b1220; color: var(--muted);
}}
.badge.human {{ color: #6ee7b7; border-color: #14532d; }}
.badge.machine {{ color: #fca5a5; border-color: #7f1d1d; }}
.badge.uncertain {{ color: #fcd34d; border-color: #78350f; }}
table {{ width: 100%; border-collapse: collapse; font-size: .92rem; }}
th, td {{ text-align: left; padding: .6rem .5rem; border-bottom: 1px solid var(--line); vertical-align: top; }}
th {{ color: var(--muted); font-weight: 600; }}
pre, code {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }}
pre {{
  overflow-x: auto; padding: 1rem; border: 1px solid var(--line); border-radius: 12px;
  background: #05080d; color: #c7d2fe;
}}
.period {{ border-top: 1px solid var(--line); padding-top: .8rem; }}
.period h3 {{ color: var(--accent); }}
.invention {{ display: grid; grid-template-columns: 4.5rem 1fr; gap: .8rem; padding: .55rem 0; }}
.year {{ color: var(--muted); font-variant-numeric: tabular-nums; }}
.verdict {{ font-size: 1.4rem; }}
footer {{
  margin-top: 3rem; padding: 1.4rem clamp(1rem, 4vw, 3rem); border-top: 1px solid var(--line);
  color: var(--muted); font-size: .82rem; display: flex; flex-wrap: wrap; gap: .8rem; justify-content: space-between;
}}
footer code {{ color: var(--ink); }}
</style>
</head>
<body>
<header>
  <a class="brand" href="/">Musée des Réussites</a>
  <nav>
    <a href="/salles">Salles</a>
    <a href="/registre">Registre</a>
    <a href="/verification">Vérification</a>
    <a href="/api/museum">API</a>
  </nav>
</header>
<main>{body}</main>
<footer>
  <span>Musée des Réussites de l'Humanité · 2006-2046</span>
  <span>request-id : <code>{safe_request}</code></span>
</footer>
</body>
</html>"""


def render_landing(museum: Museum, request_id: str) -> str:
    """Render the fallback home page with the three-line pitch."""
    cards = "".join(
        f'<a class="card" href="/salles" style="--accent:{html.escape(room.accent)}">'
        f'<div class="glyph">{html.escape(room.glyph)}</div>'
        f'<div class="tagline">{html.escape(room.name)}</div>'
        f'<div class="muted small">{html.escape(room.tagline)}</div>'
        f'<div class="small">{len(room.inventions)} inventions</div>'
        "</a>"
        for room in museum.rooms
    )
    pitch = "".join(f"<p>{html.escape(line)}</p>" for line in museum.pitch)
    body = f"""
<section class="hero">
  <h1>{html.escape(museum.title)}</h1>
  <div class="pitch">{pitch}</div>
</section>
<h2>Les huit salles</h2>
<div class="grid">{cards}</div>
<h2>Version terminal</h2>
<p>Le musée répond aussi en texte brut, sur les mêmes adresses :</p>
<pre>curl -sL /salles
curl -sL /invention/crispr-cas9
curl -sL /registre
curl -sL /verification</pre>
<p class="small muted">Le frontend Three.js n'est pas encore installé : cette page de secours
est servie depuis le backend, sans modifier le dossier web/.</p>
"""
    return _shell(museum.title, body, request_id)


def render_rooms(museum: Museum, request_id: str) -> str:
    """Render every room and its chronological timeline."""
    sections: list[str] = []
    for room in museum.rooms:
        sections.append(_room_section(museum, room))
    body = f"<h1>Salles</h1><p>Huit salles, quatre périodes, quarante-six réussites.</p>{''.join(sections)}"
    return _shell("Salles", body, request_id)


def _room_section(museum: Museum, room: Room) -> str:
    groups = museum.group_by_period(room)
    timeline = "".join(_period_block(group.period, group.inventions) for group in groups)
    return f"""
<section style="--accent:{html.escape(room.accent)}">
  <h2>{html.escape(room.glyph)} {html.escape(room.name)}</h2>
  <p><strong>{html.escape(room.tagline)}</strong> · {html.escape(room.summary)}</p>
  {timeline}
</section>
"""


def _period_block(period: Period, inventions: Iterable[Invention]) -> str:
    items = "".join(
        f'<div class="invention"><div class="year">{invention.year}</div><div>'
        f'<a href="/invention/{html.escape(invention.slug)}">{html.escape(invention.name)}</a>'
        f'<div class="muted small">{html.escape(invention.teaser)}</div></div></div>'
        for invention in inventions
    )
    if not items:
        items = '<p class="muted small">Aucune pièce pour cette période.</p>'
    return (
        f'<div class="period"><h3>{html.escape(period.label)} '
        f'<span class="muted small">{html.escape(period.range)}</span></h3>{items}</div>'
    )


def render_invention(
    invention: Invention,
    room: Room,
    period: Period,
    votes: int,
    request_id: str,
) -> str:
    """Render one invention with its real story and impact."""
    body = f"""
<p class="small"><a href="/salles">Salles</a> / {html.escape(room.name)} / {html.escape(period.label)}</p>
<h1>{html.escape(invention.name)}</h1>
<p><span class="badge">{invention.year}</span>
<span class="badge">{html.escape(period.range)}</span>
<span class="badge">{html.escape(room.tagline)}</span></p>
<p class="tagline">{html.escape(invention.teaser)}</p>
<p class="small muted">Inventeurs : {html.escape(invention.inventors)}</p>
<h2>Récit</h2><p>{html.escape(invention.story)}</p>
<h2>Impact</h2><p>{html.escape(invention.impact)}</p>
<h2>Votes</h2><p><strong>{votes}</strong> vote(s). Votez via
<code>POST /api/inventions/{html.escape(invention.slug)}/vote</code>.</p>
"""
    return _shell(invention.name, body, request_id, accent=room.accent)


def render_registry(summary: RegistrySummary, request_id: str) -> str:
    """Render confirmed humans and unmasked machines."""
    rows = "".join(
        f"<tr><td>{html.escape(entry.alias)}</td>"
        f'<td><span class="badge {html.escape(entry.verdict.value)}">'
        f"{html.escape(VERDICT_LABELS[entry.verdict.value])}</span></td>"
        f"<td>{entry.confidence:.2f}</td><td class=\"muted small\">{html.escape(entry.at)}</td></tr>"
        for entry in summary.entries
    )
    if not rows:
        rows = '<tr><td colspan="4" class="muted">Le registre est encore vide.</td></tr>'
    body = f"""
<h1>Registre des visiteurs</h1>
<div class="grid">
  <div class="card"><div class="muted small">Humains confirmés</div><div class="verdict">{summary.humans}</div></div>
  <div class="card"><div class="muted small">Machines démasquées</div><div class="verdict">{summary.machines}</div></div>
</div>
<h2>Dernières signatures</h2>
<table><thead><tr><th>Alias</th><th>Verdict</th><th>Confiance</th><th>Date</th></tr></thead>
<tbody>{rows}</tbody></table>
"""
    return _shell("Registre", body, request_id)


def render_error(status: int, message: str, request_id: str) -> str:
    """Render a browser-friendly error page."""
    body = f"""
<h1>{status}</h1>
<p>{html.escape(message)}</p>
<p class="small muted">Communiquez ce request-id au conservateur :
<code>{html.escape(request_id)}</code>.</p>
<p><a href="/">Retour à l'accueil</a></p>
"""
    return _shell(f"Erreur {status}", body, request_id)


def render_not_found(path: str, request_id: str) -> str:
    """Render a browser-friendly 404 page."""
    return render_error(404, f"La page {path} n'existe pas dans les archives.", request_id)


def render_verification(
    session: GuardianSession,
    request_id: str,
    reply: str | None = None,
) -> str:
    """Render the guardian interrogation as a minimal accessible form."""
    parts: list[str] = []
    if reply:
        parts.append(f'<p class="tagline">{html.escape(reply)}</p>')
    if session.status == "active":
        parts.extend(
            (
                f'<p><span class="badge">Question {session.step + 1}/{session.total}</span></p>',
                f'<p>{html.escape(session.question or "")}</p>',
                (
                    f'<form method="post" action="/verification/'
                    f'{html.escape(session.session_id)}">'
                    '<textarea name="r" maxlength="2000" required rows="4" '
                    'style="width:100%;padding:1rem;border-radius:12px;'
                    'border:1px solid var(--line);background:#05080d;color:var(--ink)"></textarea>'
                    '<p><button type="submit">Répondre au gardien</button></p>'
                    "</form>"
                ),
            )
        )
    elif session.status == "completed" and session.verdict is not None:
        verdict = session.verdict
        parts.extend(
            (
                f"<h2>Verdict : {html.escape(VERDICT_LABELS[verdict.label.value])}</h2>",
                f"<p>Confiance : {int(verdict.confidence * 100)} %</p>",
                f"<p>{html.escape(verdict.reasoning)}</p>",
            )
        )
        rows = "".join(
            f"<tr><td>{html.escape(signal.name)}</td>"
            f"<td>{signal.weight:+.2f}</td>"
            f"<td>{html.escape(signal.note)}</td></tr>"
            for signal in verdict.signals
        )
        parts.append(
            "<table><thead><tr><th>Signal</th><th>Poids</th><th>Note</th></tr></thead>"
            f"<tbody>{rows}</tbody></table>"
        )
        parts.append('<p><a href="/registre">Voir le registre des visiteurs</a></p>')
    else:
        parts.append("<p>Cet interrogatoire a été abandonné. Le registre reste ouvert.</p>")
        parts.append('<p><a href="/verification">Recommencer</a></p>')
    return _shell("Poste de vérification", "".join(parts), request_id)
