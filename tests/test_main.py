from __future__ import annotations

import uvicorn
from app.main import run


def test_run_binds_localhost_by_default(monkeypatch) -> None:
    monkeypatch.delenv("HOST", raising=False)
    monkeypatch.delenv("PORT", raising=False)
    calls: list[tuple[tuple[str, ...], dict[str, object]]] = []

    def fake_run(*args: str, **kwargs: object) -> None:
        calls.append((args, kwargs))

    monkeypatch.setattr(uvicorn, "run", fake_run)

    run()

    assert calls == [(("app.main:app",), {"host": "127.0.0.1", "port": 8000})]


def test_run_reads_host_and_port_from_environment(monkeypatch) -> None:
    monkeypatch.setenv("HOST", "127.0.0.2")
    monkeypatch.setenv("PORT", "9123")
    calls: list[tuple[tuple[str, ...], dict[str, object]]] = []

    def fake_run(*args: str, **kwargs: object) -> None:
        calls.append((args, kwargs))

    monkeypatch.setattr(uvicorn, "run", fake_run)

    run()

    assert calls == [(("app.main:app",), {"host": "127.0.0.2", "port": 9123})]
