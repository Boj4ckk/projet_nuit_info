from __future__ import annotations

import base64
from pathlib import Path

import pytest
from app.config import Settings
from app.main import create_app
from fastapi.testclient import TestClient

DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "museum.json"
AUTH = {
    "Authorization": "Basic " + base64.b64encode(b"admin:test-password").decode("ascii")
}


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
    return TestClient(create_app(settings), raise_server_exceptions=False)


def test_admin_requires_basic_auth(client: TestClient) -> None:
    response = client.get("/admin/erreurs")
    assert response.status_code == 401
    assert response.headers["www-authenticate"].startswith("Basic")

    wrong = client.get(
        "/admin/erreurs",
        headers={"Authorization": "Basic " + base64.b64encode(b"admin:wrong").decode()},
    )
    assert wrong.status_code == 401


def test_admin_shows_grouped_errors_and_filters(client: TestClient) -> None:
    obs = client.app.state.services.obs
    obs.error(
        component="api",
        operation="GET /api/rooms/{slug}",
        message="room lookup failed",
        exc=KeyError("salle-inconnue"),
        request_id="req-admin-1",
        context={"authorization": "Bearer top-secret"},
    )
    response = client.get("/admin/erreurs", headers=AUTH)
    assert response.status_code == 200
    assert "Console des erreurs" in response.text
    assert "room lookup failed" in response.text
    assert "top-secret" not in response.text

    filtered = client.get("/admin/erreurs?component=db", headers=AUTH)
    assert filtered.status_code == 200
    assert "room lookup failed" not in filtered.text

    by_request = client.get("/admin/erreurs?request_id=req-admin-1", headers=AUTH)
    assert by_request.status_code == 200
    assert "GET /api/rooms/{slug}" in by_request.text


def test_admin_entry_detail_has_traceback_and_sql(client: TestClient) -> None:
    obs = client.app.state.services.obs
    obs.error(
        component="db",
        operation="sqlite:insert_vote",
        message="insert failed",
        exc=RuntimeError("disk full"),
        request_id="req-detail",
        sql="INSERT INTO votes (alias) VALUES (?)",
        context={"parameter_count": 1},
    )
    groups = obs.query_groups(component="db")
    entry_id = obs.query_occurrences(groups[0]["fingerprint"])[0]["id"]
    response = client.get(f"/admin/erreurs?entry={entry_id}", headers=AUTH)
    assert response.status_code == 200
    assert "insert failed" in response.text
    assert "INSERT INTO votes" in response.text
    assert "disk full" in response.text


def test_boom_triggers_sql_and_db_errors(client: TestClient) -> None:
    sql_response = client.get("/admin/boom?kind=sql", headers=AUTH)
    assert sql_response.status_code == 500
    assert sql_response.headers["x-request-id"]
    groups = client.app.state.services.obs.query_groups(component="db")
    assert groups
    occurrences = client.app.state.services.obs.query_occurrences(groups[0]["fingerprint"])
    assert any("admin_boom" in row["operation"] for row in occurrences)

    db_response = client.get("/admin/boom?kind=db", headers=AUTH)
    assert db_response.status_code == 500
    assert client.app.state.services.obs.query_groups(component="db")


def test_boom_triggers_code_http_and_llm_errors(client: TestClient) -> None:
    code = client.get("/admin/boom?kind=code", headers=AUTH)
    assert code.status_code == 500
    assert client.app.state.services.obs.query_groups(component="http")

    http = client.get("/admin/boom?kind=http", headers=AUTH)
    assert http.status_code == 500

    llm = client.get("/admin/boom?kind=llm", headers=AUTH)
    assert llm.status_code == 200
    assert "LLM" in llm.text
    groups = client.app.state.services.obs.query_groups(component="llm")
    assert groups
    assert groups[0]["level"] == "WARNING"


def test_admin_accepts_case_insensitive_basic_scheme(client: TestClient) -> None:
    response = client.get(
        "/admin/erreurs",
        headers={"Authorization": AUTH["Authorization"].replace("Basic", "basic")},
    )

    assert response.status_code == 200


def test_admin_rejects_malformed_authorization(client: TestClient) -> None:
    encoded_without_separator = base64.b64encode(b"admin").decode("ascii")
    for header in (
        "Basic",
        "Basic !!!",
        "Bearer abc",
        f"Basic {encoded_without_separator}",
    ):
        response = client.get("/admin/erreurs", headers={"Authorization": header})
        assert response.status_code == 401
