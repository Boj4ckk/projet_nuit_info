from __future__ import annotations

import html

from app.adapters.http import html_fallback
from app.domain.gardien import GuardianSession, GuardianSignal, GuardianVerdict, Question
from app.domain.museum import Museum
from app.domain.registre import VerdictLabel, make_entry, summarize


def session(
    *,
    status: str = "active",
    verdict: GuardianVerdict | None = None,
) -> GuardianSession:
    question = Question("odeur", "Décrivez l'odeur de la pièce.", "sensory")
    return GuardianSession(
        session_id="abc123def456-2046",
        step=0 if status == "active" else 1,
        total=1,
        questions=(question,),
        answers=() if status == "active" else ("réponse",),
        status=status,
        verdict=verdict,
        created_at="2026-01-01T00:00:00.000Z",
        updated_at="2026-01-01T00:00:00.000Z",
    )


def verdict() -> GuardianVerdict:
    return GuardianVerdict(
        label=VerdictLabel.HUMAN,
        confidence=0.82,
        reasoning="Le récit est cohérent et situé.",
        signals=(GuardianSignal("sensoriel", 0.4, "Détail incarné"),),
    )


def test_render_landing_lists_rooms_and_pitch(museum: Museum) -> None:
    page = html_fallback.render_landing(museum, "req-landing")

    assert html.escape(museum.title) in page
    assert page.count('class="card"') == len(museum.rooms)
    assert "Les huit salles" in page
    assert "req-landing" in page


def test_render_rooms_contains_timeline(museum: Museum) -> None:
    page = html_fallback.render_rooms(museum, "req-rooms")

    assert "<h1>Salles</h1>" in page
    assert "Fondations" in page
    assert "crispr-cas9" in page
    assert "req-rooms" in page


def test_render_invention_contains_story_impact_and_votes(museum: Museum) -> None:
    room = museum.get_room("sante-vivant")
    invention = museum.get_invention("crispr-cas9")
    period = museum.get_period(invention.period)

    page = html_fallback.render_invention(invention, room, period, 7, "req-invention")

    assert invention.name in page
    assert html.escape(invention.story) in page
    assert html.escape(invention.impact) in page
    assert "<strong>7</strong> vote(s)" in page
    assert "req-invention" in page


def test_render_registry_contains_entries_and_counts() -> None:
    summary = summarize((make_entry("Alice", "human", 0.9, "2026-01-01T00:00:00Z"),))

    page = html_fallback.render_registry(summary, "req-registry")

    assert "Alice" in page
    assert "humain confirmé" in page
    assert "0.90" in page
    assert "req-registry" in page


def test_render_registry_handles_empty_entries() -> None:
    page = html_fallback.render_registry(summarize(()), "req-empty")

    assert "Le registre est encore vide." in page


def test_render_error_escapes_message_and_request_id() -> None:
    page = html_fallback.render_error(500, "<script>alert(1)</script>", "<req>")

    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page
    assert "&lt;req&gt;" in page
    assert "<h1>500</h1>" in page


def test_render_not_found_includes_path() -> None:
    page = html_fallback.render_not_found("/inconnu", "req-404")

    assert html.escape("La page /inconnu n'existe pas dans les archives.") in page
    assert "<h1>404</h1>" in page


def test_render_verification_active_shows_question_and_form() -> None:
    page = html_fallback.render_verification(session(), "req-active", reply="Bienvenue.")

    assert "Bienvenue." in page
    assert "Question 1/1" in page
    assert html.escape("Décrivez l'odeur de la pièce.") in page
    assert 'action="/verification/abc123def456-2046"' in page


def test_render_verification_completed_shows_verdict_and_signals() -> None:
    page = html_fallback.render_verification(
        session(status="completed", verdict=verdict()), "req-done"
    )

    assert "Verdict : humain confirmé" in page
    assert "Confiance : 82 %" in page
    assert "sensoriel" in page
    assert "Détail incarné" in page


def test_render_verification_abandoned_offers_restart() -> None:
    page = html_fallback.render_verification(session(status="abandoned"), "req-abandoned")

    assert "Cet interrogatoire a été abandonné." in page
    assert 'href="/verification"' in page
