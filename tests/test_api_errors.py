from __future__ import annotations

from pathlib import Path

import pytest
from app.config import Settings
from app.domain.museum import MuseumDataError
from app.main import create_app
from fastapi.testclient import TestClient

DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "museum.json"


def make_settings(tmp_path: Path, **overrides: object) -> Settings:
    values: dict[str, object] = {
        "llm_api_key": None,
        "llm_base_url": "https://api.deepseek.com/v1",
        "llm_model": "deepseek-chat",
        "admin_user": "admin",
        "admin_password": "test-password",
        "db_path": str(tmp_path / "museum.db"),
        "web_dir": tmp_path / "web",
        "museum_path": DATA_PATH,
        "environment": "test",
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    return TestClient(create_app(make_settings(tmp_path)))


def test_unknown_room_is_a_json_404(client: TestClient) -> None:
    response = client.get("/api/rooms/inconnue")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "room_not_found"
    assert response.headers["content-type"].startswith("application/json")


def test_unknown_invention_is_a_json_404(client: TestClient) -> None:
    response = client.get("/api/inventions/inconnue")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "invention_not_found"


def test_vote_on_unknown_invention_is_a_json_404(client: TestClient) -> None:
    response = client.post("/api/inventions/inconnue/vote", json={"alias": "ada"})

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "invention_not_found"


def test_vote_alias_over_limit_is_a_validation_error(client: TestClient) -> None:
    response = client.post(
        "/api/inventions/crispr-cas9/vote",
        json={"alias": "a" * 49},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_answer_to_unknown_session_is_a_json_404(client: TestClient) -> None:
    response = client.post(
        "/api/guardian/sessions/inconnue-2046/answers",
        json={"answer": "Bonjour."},
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "guardian_session_not_found"


def test_abandon_unknown_session_is_a_json_404(client: TestClient) -> None:
    response = client.post("/api/guardian/sessions/inconnue-2046/abandon")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "guardian_session_not_found"


def test_api_method_not_allowed_is_json(client: TestClient) -> None:
    response = client.get("/api/guardian/sessions")

    assert response.status_code == 405
    assert response.json()["error"]["code"] == "method_not_allowed"


def test_api_ignores_browser_accept_header(client: TestClient) -> None:
    response = client.get(
        "/api/museum",
        headers={"Accept": "text/html", "User-Agent": "Mozilla/5.0"},
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")


def test_invention_detail_contract_uses_camel_case(client: TestClient) -> None:
    response = client.get("/api/inventions/crispr-cas9")

    assert response.status_code == 200
    payload = response.json()
    assert set(payload) == {
        "slug",
        "name",
        "year",
        "period",
        "inventors",
        "roomSlug",
        "story",
        "impact",
        "votes",
    }


def test_create_app_refuses_invalid_dataset(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, museum_path=tmp_path / "absent.json")

    with pytest.raises(MuseumDataError):
        create_app(settings)


def test_root_serves_index_when_present(tmp_path: Path) -> None:
    web_dir = tmp_path / "web"
    web_dir.mkdir()
    (web_dir / "index.html").write_text("<h1>musee</h1>", encoding="utf-8")
    client = TestClient(create_app(make_settings(tmp_path, web_dir=web_dir)))

    response = client.get("/", headers={"Accept": "text/html"})

    assert response.status_code == 200
    assert "musee" in response.text


def test_lazy_app_attribute(monkeypatch: pytest.MonkeyPatch) -> None:
    import app.main as main_module

    sentinel = object()
    monkeypatch.setattr(main_module, "create_app", lambda: sentinel)

    assert main_module.__getattr__("app") is sentinel
    monkeypatch.delitem(main_module.__dict__, "app", raising=False)
    with pytest.raises(AttributeError):
        main_module.__getattr__("unknown")
