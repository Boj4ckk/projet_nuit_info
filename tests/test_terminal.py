from __future__ import annotations

import re
from pathlib import Path

import pytest
from app.adapters.render.text import visible_width
from app.config import Settings
from app.main import create_app
from fastapi.testclient import TestClient

DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "museum.json"
CURL = {"User-Agent": "curl/8.5.0", "Accept": "*/*"}
BROWSER = {"User-Agent": "Mozilla/5.0", "Accept": "text/html"}


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    web_dir = tmp_path / "web"
    web_dir.mkdir()
    settings = Settings(
        llm_api_key=None,
        llm_base_url="https://api.deepseek.com/v1",
        llm_model="deepseek-chat",
        admin_user="admin",
        admin_password="test-password",
        db_path=str(tmp_path / "museum.db"),
        web_dir=web_dir,
        museum_path=DATA_PATH,
        environment="test",
    )
    return TestClient(create_app(settings))


def assert_terminal(response, status: int = 200) -> None:
    assert response.status_code == status
    assert response.headers["content-type"].startswith("text/plain")
    assert response.headers["vary"] == "Accept, User-Agent"
    assert response.headers["x-request-id"]
    assert "<" not in response.text
    for line in response.text.splitlines():
        assert visible_width(line) <= 80, line


def test_root_pitch_and_commands_are_terminal_safe(client: TestClient) -> None:
    response = client.get("/", headers=CURL)
    assert_terminal(response)
    assert "Commandes : /salles  /registre  /verification" in response.text
    assert "request-id :" in response.text


def test_rooms_screen_lists_all_rooms(client: TestClient) -> None:
    response = client.get("/salles", headers=CURL)
    assert_terminal(response)
    for room in (
        "Santé & Vivant",
        "Science Fondamentale",
        "Intelligence & Machines",
        "Énergie & Climat",
        "Matière & Fabrication",
        "Espace & Exploration",
        "Nourrir & Abreuver",
        "Savoirs & Lien",
    ):
        assert room in response.text
    assert "Périodes :" in response.text
    assert "request-id :" in response.text


def test_invention_screen_shows_story_votes_and_command(client: TestClient) -> None:
    client.post("/api/inventions/crispr-cas9/vote")
    response = client.get("/invention/crispr-cas9", headers=CURL)
    assert_terminal(response)
    assert "CRISPR-Cas9" in response.text
    assert "RÉCIT" in response.text
    assert "IMPACT" in response.text
    assert "Votes : 1" in response.text
    assert "/api/inventions/crispr-cas9/vote" in response.text


def test_registry_shows_empty_state_then_votes_and_humans(client: TestClient) -> None:
    empty = client.get("/registre", headers=CURL)
    assert_terminal(empty)
    assert "Le registre est encore vide" in empty.text
    assert "Aucun vote pour l'instant" in empty.text

    client.post("/api/inventions/crispr-cas9/vote")
    voted = client.get("/registre", headers=CURL)
    assert_terminal(voted)
    assert "PALMARÈS DES VOTES" in voted.text
    assert "CRISPR-Cas9" in voted.text

    session_id = start_guardian(client)
    complete_guardian(client, session_id)
    signed = client.get("/registre", headers=CURL)
    assert_terminal(signed)
    assert "Humains confirmés : 1" in signed.text
    assert "visiteur-" in signed.text


def test_verification_terminal_flow_and_browser_fallback(client: TestClient) -> None:
    start = client.get("/verification", headers=CURL)
    assert_terminal(start)
    assert "Encore un qui veut signer le registre" in start.text
    assert "Question 1/6" in start.text
    assert 'curl -sL -d "r=VOTRE RÉPONSE" \\' in start.text
    session_id = extract_session_id(start.text)

    first = client.post(
        f"/verification/{session_id}",
        headers=CURL,
        data={"r": "Je sens le bois froid et j'entends la pluie sur le toit."},
    )
    assert_terminal(first)
    assert "Question 2/6" in first.text

    final = complete_guardian(client, session_id, ANSWERS[1:])
    assert_terminal(final)
    assert "VERDICT" in final.text
    assert "Le registre a été mis à jour" in final.text

    browser = client.get(f"/verification/{session_id}", headers=BROWSER)
    assert browser.status_code == 200
    assert browser.headers["content-type"].startswith("text/html")
    assert "Verdict :" in browser.text

    browser_answer = client.post(
        f"/verification/{session_id}",
        headers=BROWSER,
        data={"r": "Encore une réponse."},
    )
    assert browser_answer.status_code == 409
    assert browser_answer.headers["content-type"].startswith("text/html")


def test_browser_rooms_and_unknown_invention_fallbacks(client: TestClient) -> None:
    rooms = client.get("/salles", headers=BROWSER)
    assert rooms.status_code == 200
    assert rooms.headers["content-type"].startswith("text/html")
    assert "<!doctype html>" in rooms.text

    missing = client.get("/invention/inconnue", headers=CURL)
    assert_terminal(missing, 404)
    assert "Pièce introuvable" in missing.text


def extract_session_id(text: str) -> str:
    match = re.search(r"verification/([0-9a-f]{12}-2046)", text)
    assert match is not None
    return match.group(1)


def start_guardian(client: TestClient) -> str:
    response = client.get("/verification", headers=CURL)
    assert_terminal(response)
    return extract_session_id(response.text)


ANSWERS = (
    "Je sens le bois froid sous mes doigts et j'entends la pluie.",
    "J'ai marché jusqu'ici, le sol était humide.",
    "La lumière jaune tombe sur le comptoir.",
    "Je suis venu seul, vers 21 heures.",
    "L'odeur de poussière me reste dans la gorge.",
    "Je ne suis pas une machine, j'ai froid aux mains.",
)


def complete_guardian(client: TestClient, session_id: str, answers=ANSWERS):
    response = None
    for answer in answers:
        response = client.post(
            f"/verification/{session_id}",
            headers=CURL,
            data={"r": answer},
        )
    assert response is not None
    return response


def test_unknown_verification_session_is_a_terminal_404(client: TestClient) -> None:
    response = client.get("/verification/inconnue-2046", headers=CURL)

    assert_terminal(response, 404)
    assert "Session de vérification introuvable." in response.text


def test_empty_terminal_answer_is_rejected(client: TestClient) -> None:
    session_id = start_guardian(client)

    response = client.post(
        f"/verification/{session_id}",
        headers=CURL,
        data={"r": "   "},
    )

    assert_terminal(response, 422)
    assert "La réponse est vide." in response.text


def test_closed_terminal_session_is_rejected(client: TestClient) -> None:
    session_id = start_guardian(client)
    complete_guardian(client, session_id)

    response = client.post(
        f"/verification/{session_id}",
        headers=CURL,
        data={"r": "Encore une réponse."},
    )

    assert_terminal(response, 409)
    assert "Cet interrogatoire est déjà terminé." in response.text


def test_browser_verification_start_returns_form(client: TestClient) -> None:
    response = client.get("/verification", headers=BROWSER)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert 'method="post"' in response.text
    assert "Répondre au gardien" in response.text


def test_browser_invention_returns_html(client: TestClient) -> None:
    response = client.get("/invention/crispr-cas9", headers=BROWSER)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "CRISPR-Cas9" in response.text
    assert "Récit" in response.text
