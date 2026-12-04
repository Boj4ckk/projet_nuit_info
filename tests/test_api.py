from __future__ import annotations

from pathlib import Path

import pytest
from app.adapters.render.text import visible_width
from app.config import Settings
from app.main import create_app
from fastapi.testclient import TestClient

DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "museum.json"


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


def test_museum_contract_uses_camel_case(client: TestClient) -> None:
    response = client.get("/api/museum")
    assert response.status_code == 200
    payload = response.json()
    assert set(payload) == {"title", "pitch", "periods", "rooms"}
    assert len(payload["pitch"]) == 3
    assert len(payload["periods"]) == 4
    assert len(payload["rooms"]) == 8
    assert payload["rooms"][0]["inventionCount"] == 6
    assert payload["rooms"][0]["accent"].startswith("#")


def test_room_timeline_contains_all_periods(client: TestClient) -> None:
    response = client.get("/api/rooms/sante-vivant")
    assert response.status_code == 200
    payload = response.json()
    assert [group["period"] for group in payload["timeline"]] == [
        "fondations",
        "percees",
        "deploiement",
        "maturite",
    ]
    assert all("inventions" in group for group in payload["timeline"])


def test_invention_vote_is_idempotent_per_alias(client: TestClient) -> None:
    first = client.post("/api/inventions/crispr-cas9/vote", json={"alias": "ada"})
    second = client.post("/api/inventions/crispr-cas9/vote", json={"alias": "ada"})
    assert first.status_code == 200
    assert first.json() == {"slug": "crispr-cas9", "votes": 1}
    assert second.json() == {"slug": "crispr-cas9", "votes": 1}
    detail = client.get("/api/inventions/crispr-cas9")
    assert detail.json()["votes"] == 1
    assert detail.json()["roomSlug"] == "sante-vivant"


def test_anonymous_vote_counts_each_call(client: TestClient) -> None:
    first = client.post("/api/inventions/crispr-cas9/vote")
    second = client.post("/api/inventions/crispr-cas9/vote")
    assert first.json()["votes"] == 1
    assert second.json()["votes"] == 2


def test_registry_is_empty_at_start(client: TestClient) -> None:
    response = client.get("/api/registry")
    assert response.status_code == 200
    assert response.json() == {"humans": 0, "machines": 0, "entries": []}


def test_unknown_api_route_returns_json_error(client: TestClient) -> None:
    response = client.get("/api/does-not-exist")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")
    assert response.json()["error"]["code"] == "not_found"


def test_curl_root_returns_text_without_html(client: TestClient) -> None:
    response = client.get(
        "/", headers={"User-Agent": "curl/8.5.0", "Accept": "*/*"}
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    assert "<" not in response.text
    assert response.headers["vary"] == "Accept, User-Agent"
    assert response.headers["x-request-id"]
    for line in response.text.splitlines():
        assert visible_width(line) <= 80


def test_browser_root_returns_html_fallback(client: TestClient) -> None:
    response = client.get(
        "/", headers={"User-Agent": "Mozilla/5.0", "Accept": "text/html"}
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "<!doctype html>" in response.text


def test_unknown_route_returns_text_to_curl(client: TestClient) -> None:
    response = client.get("/inconnu", headers={"User-Agent": "curl/8.5.0"})
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("text/plain")
    assert "<" not in response.text


def test_validation_error_is_json_for_api(client: TestClient) -> None:
    response = client.post("/api/inventions/crispr-cas9/vote", json={"alias": 3})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
