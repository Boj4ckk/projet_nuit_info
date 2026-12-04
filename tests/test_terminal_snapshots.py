from __future__ import annotations

import os
import random
import re
from pathlib import Path

import pytest
from app.config import Settings
from app.main import create_app
from fastapi.testclient import TestClient

DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "museum.json"
SNAPSHOTS = Path(__file__).with_name("snapshots")
CURL = {"User-Agent": "curl/8.5.0", "Accept": "*/*"}
SESSION_PATTERN = re.compile(r"[0-9a-f]{12}-2046")
REQUEST_PATTERN = re.compile(r"request-id : [0-9a-f]{32}")
ANSWERS = (
    "Je sens le bois froid sous mes doigts et j'entends la pluie.",
    "J'ai marché jusqu'ici, le sol était humide.",
    "La lumière jaune tombe sur le comptoir.",
    "Je suis venu seul, vers 21 heures.",
    "L'odeur de poussière me reste dans la gorge.",
    "Je ne suis pas une machine, j'ai froid aux mains.",
)


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    from app.adapters import services as services_module

    original_start = services_module.start_session

    def seeded_start(session_id, now, **kwargs):
        return original_start(session_id, now, rng=random.Random(7), **kwargs)

    monkeypatch.setattr(services_module, "start_session", seeded_start)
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


def normalize(text: str) -> str:
    text = SESSION_PATTERN.sub("<session-id>", text)
    return REQUEST_PATTERN.sub("request-id : <request-id>", text)


def assert_snapshot(name: str, response) -> None:
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    actual = normalize(response.text)
    path = SNAPSHOTS / name
    if os.environ.get("UPDATE_SNAPSHOTS") == "1":
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(actual, encoding="utf-8")
    expected = path.read_text(encoding="utf-8")
    assert actual == expected, f"snapshot changed: {path}"


def start_session(client: TestClient) -> str:
    response = client.get("/verification", headers=CURL)
    match = SESSION_PATTERN.search(response.text)
    assert match is not None
    return match.group(0)


def test_root_golden_master(client: TestClient) -> None:
    assert_snapshot("root.txt", client.get("/", headers=CURL))


def test_rooms_golden_master(client: TestClient) -> None:
    assert_snapshot("salles.txt", client.get("/salles", headers=CURL))


def test_invention_golden_master(client: TestClient) -> None:
    assert_snapshot("invention.txt", client.get("/invention/crispr-cas9", headers=CURL))


def test_registry_golden_master(client: TestClient) -> None:
    assert_snapshot("registre.txt", client.get("/registre", headers=CURL))


def test_verification_start_golden_master(client: TestClient) -> None:
    assert_snapshot("verification-start.txt", client.get("/verification", headers=CURL))


def test_verification_answer_golden_master(client: TestClient) -> None:
    session_id = start_session(client)

    response = client.post(
        f"/verification/{session_id}",
        headers=CURL,
        data={"r": ANSWERS[0]},
    )

    assert_snapshot("verification-answer.txt", response)


def test_verification_final_golden_master(client: TestClient) -> None:
    session_id = start_session(client)

    for answer in ANSWERS:
        response = client.post(
            f"/verification/{session_id}",
            headers=CURL,
            data={"r": answer},
        )

    assert_snapshot("verification-final.txt", response)
