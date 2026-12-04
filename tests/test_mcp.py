from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from app.adapters.mcp.server import (
    SlidingWindowLimiter,
    _session_key,
    _vote_invention_tool,
)
from app.config import Settings
from app.domain.registre import RegistryError
from app.main import create_app
from fastapi.testclient import TestClient
from mcp.server.fastmcp.exceptions import ToolError

DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "museum.json"
HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
ANSWERS = (
    "Je sens le bois froid sous mes doigts et j'entends la pluie.",
    "J'ai marché jusqu'ici, le sol était humide.",
    "La lumière jaune tombe sur le comptoir.",
    "Je suis venu seul, vers 21 heures.",
    "L'odeur de poussière me reste dans la gorge.",
    "Je ne suis pas une machine, j'ai froid aux mains.",
)


class McpSession:
    def __init__(self, client: TestClient) -> None:
        self.client = client
        self.next_id = 1
        response = client.post(
            "/mcp",
            headers=HEADERS,
            json={
                "jsonrpc": "2.0",
                "id": self._id(),
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-11-25",
                    "capabilities": {},
                    "clientInfo": {"name": "pytest", "version": "1.0"},
                },
            },
        )
        assert response.status_code == 200
        self.session_id = response.headers["mcp-session-id"]
        self.headers = {**HEADERS, "mcp-session-id": self.session_id}
        payload = _payload(response)
        assert payload["result"]["serverInfo"]["name"] == "Musee des Reussites de l'Humanite"
        notified = client.post(
            "/mcp",
            headers=self.headers,
            json={"jsonrpc": "2.0", "method": "notifications/initialized"},
        )
        assert notified.status_code == 202

    def _id(self) -> int:
        current = self.next_id
        self.next_id += 1
        return current

    def request(self, method: str, params: dict[str, object] | None = None) -> dict[str, object]:
        response = self.client.post(
            "/mcp",
            headers=self.headers,
            json={
                "jsonrpc": "2.0",
                "id": self._id(),
                "method": method,
                "params": params or {},
            },
        )
        assert response.status_code == 200
        payload = _payload(response)
        assert "error" not in payload, payload
        return payload["result"]

    def call(self, name: str, arguments: dict[str, object]) -> dict[str, object]:
        result = self.request("tools/call", {"name": name, "arguments": arguments})
        return result.get("structuredContent", {})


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
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def _payload(response) -> dict[str, object]:
    for line in response.text.splitlines():
        if line.startswith("data: "):
            return json.loads(line[6:])
    raise AssertionError(f"no SSE data in {response.text!r}")


def test_tools_are_named_documented_and_typed(client: TestClient) -> None:
    session = McpSession(client)
    tools = session.request("tools/list")["tools"]
    names = {tool["name"] for tool in tools}
    assert names == {
        "search_inventions",
        "get_invention",
        "vote_invention",
        "attempt_verification",
        "get_registry",
    }
    for tool in tools:
        assert tool["description"]
        assert tool["inputSchema"]["type"] == "object"


def test_search_and_get_invention_read_the_real_dataset(client: TestClient) -> None:
    session = McpSession(client)
    found = session.call("search_inventions", {"query": "CRISPR"})
    assert found["count"] == 1
    assert found["inventions"][0]["slug"] == "crispr-cas9"
    assert found["inventions"][0]["room"] == "Santé & Vivant"

    detail = session.call("get_invention", {"slug": "crispr-cas9"})
    assert detail["name"].startswith("CRISPR-Cas9")
    assert detail["story"]
    assert detail["impact"]
    assert detail["votes"] == 0

    filtered = session.call(
        "search_inventions", {"query": "", "room": "espace-exploration", "limit": 3}
    )
    assert filtered["count"] == 6
    assert len(filtered["inventions"]) == 3
    assert all(item["roomSlug"] == "espace-exploration" for item in filtered["inventions"])


def test_vote_is_idempotent_by_alias_and_anonymous_is_distinct(client: TestClient) -> None:
    session = McpSession(client)
    first = session.call("vote_invention", {"slug": "crispr-cas9", "alias": "ada"})
    second = session.call("vote_invention", {"slug": "crispr-cas9", "alias": "ada"})
    assert first["votes"] == second["votes"] == 1

    anonymous_one = session.call("vote_invention", {"slug": "crispr-cas9"})
    anonymous_two = session.call("vote_invention", {"slug": "crispr-cas9"})
    assert anonymous_one["votes"] == 2
    assert anonymous_two["votes"] == 3

    detail = session.call("get_invention", {"slug": "crispr-cas9"})
    assert detail["votes"] == 3


def test_attempt_verification_runs_six_turns_and_signs_registry(client: TestClient) -> None:
    session = McpSession(client)
    turn = session.call("attempt_verification", {"answer": ANSWERS[0]})
    assert turn["status"] == "active"
    assert turn["step"] == 2
    assert turn["sessionId"].endswith("-2046")
    assert turn["reply"]

    for answer in ANSWERS[1:]:
        turn = session.call(
            "attempt_verification",
            {"answer": answer, "session_id": turn["sessionId"]},
        )
    assert turn["status"] == "completed"
    assert turn["step"] == 6
    assert turn["question"] is None
    assert turn["verdict"]["label"] in {"human", "machine", "uncertain"}
    assert turn["verdict"]["signals"]

    registry = session.call("get_registry", {})
    assert registry["humans"] + registry["machines"] == 1
    assert registry["entries"][0]["alias"].startswith("visiteur-")


def test_tool_input_validation_rejects_bad_values(client: TestClient) -> None:
    session = McpSession(client)
    bad_slug = session.request(
        "tools/call",
        {"name": "vote_invention", "arguments": {"slug": "Pas un slug !"}},
    )
    assert bad_slug["isError"] is True
    bad_limit = session.request(
        "tools/call",
        {"name": "search_inventions", "arguments": {"limit": 0}},
    )
    assert bad_limit["isError"] is True


def test_sliding_window_limiter_blocks_then_recovers() -> None:
    limiter = SlidingWindowLimiter(limit=2, window_s=10)
    limiter.check("session", now=0)
    limiter.check("session", now=1)
    with pytest.raises(ToolError):
        limiter.check("session", now=2)
    limiter.check("session", now=12)


def test_search_rejects_unknown_room_and_period(client: TestClient) -> None:
    session = McpSession(client)

    for arguments in ({"room": "inconnue"}, {"period": "inconnue"}):
        result = session.request(
            "tools/call",
            {"name": "search_inventions", "arguments": arguments},
        )
        assert result["isError"] is True


def test_read_and_write_tools_reject_unknown_invention(client: TestClient) -> None:
    session = McpSession(client)

    for name, arguments in (
        ("get_invention", {"slug": "inconnue"}),
        ("vote_invention", {"slug": "inconnue", "alias": "ada"}),
    ):
        result = session.request("tools/call", {"name": name, "arguments": arguments})
        assert result["isError"] is True


def test_verification_rejects_unknown_session(client: TestClient) -> None:
    session = McpSession(client)

    result = session.request(
        "tools/call",
        {
            "name": "attempt_verification",
            "arguments": {"answer": "Bonjour.", "session_id": "abc123def456-2046"},
        },
    )

    assert result["isError"] is True


def test_tool_validation_rejects_short_alias_and_large_limit(client: TestClient) -> None:
    session = McpSession(client)

    for name, arguments in (
        ("vote_invention", {"slug": "crispr-cas9", "alias": "a"}),
        ("search_inventions", {"limit": 21}),
    ):
        result = session.request("tools/call", {"name": name, "arguments": arguments})
        assert result["isError"] is True


def test_session_key_falls_back_to_anonymous() -> None:
    assert _session_key(None) == "anonymous"
    empty = SimpleNamespace(request_context=SimpleNamespace(request=None))
    assert _session_key(empty) == "anonymous"


def test_session_key_reads_headers_and_client_host() -> None:
    session_ctx = SimpleNamespace(
        request_context=SimpleNamespace(
            request=SimpleNamespace(headers={"mcp-session-id": "abc"})
        )
    )
    assert _session_key(session_ctx) == "mcp:abc"

    forwarded_ctx = SimpleNamespace(
        request_context=SimpleNamespace(
            request=SimpleNamespace(headers={"x-forwarded-for": "1.2.3.4, 5.6.7.8"})
        )
    )
    assert _session_key(forwarded_ctx) == "ip:1.2.3.4"

    client_ctx = SimpleNamespace(
        request_context=SimpleNamespace(
            request=SimpleNamespace(headers=None, client=SimpleNamespace(host="9.9.9.9"))
        )
    )
    assert _session_key(client_ctx) == "ip:9.9.9.9"


def test_vote_tool_maps_registry_error() -> None:
    class FakeService:
        def vote(self, slug: str, alias: str | None) -> tuple[str, int]:
            raise RegistryError("alias invalide")

    services = SimpleNamespace(museum_service=FakeService())
    limiter = SlidingWindowLimiter()

    with pytest.raises(ToolError, match="Alias invalide"):
        _vote_invention_tool(services, limiter, None, "crispr-cas9", "bad alias")
