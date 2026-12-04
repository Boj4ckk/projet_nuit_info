from __future__ import annotations

import logging
import os
from pathlib import Path

import pytest
from app.config import Settings

SETTINGS_KEYS = (
    "LLM_API_KEY",
    "LLM_BASE_URL",
    "LLM_MODEL",
    "ADMIN_USER",
    "ADMIN_PASSWORD",
    "MUSEUM_DB_PATH",
    "WEB_DIR",
    "MUSEUM_PATH",
    "MUSEUM_ENV",
)


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in SETTINGS_KEYS:
        monkeypatch.delenv(key, raising=False)


def test_settings_reads_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("LLM_API_KEY", "sk-test-key")
    monkeypatch.setenv("LLM_BASE_URL", "https://example.test/v1")
    monkeypatch.setenv("LLM_MODEL", "test-model")
    monkeypatch.setenv("ADMIN_USER", "root")
    monkeypatch.setenv("ADMIN_PASSWORD", "long-password")
    monkeypatch.setenv("MUSEUM_DB_PATH", "custom.db")
    monkeypatch.setenv("WEB_DIR", "public")
    monkeypatch.setenv("MUSEUM_PATH", "data/custom.json")
    monkeypatch.setenv("MUSEUM_ENV", "production")

    settings = Settings.from_env(tmp_path / "absent.env")

    assert settings.llm_api_key == "sk-test-key"
    assert settings.llm_base_url == "https://example.test/v1"
    assert settings.llm_model == "test-model"
    assert settings.admin_user == "root"
    assert settings.admin_password == "long-password"
    assert settings.db_path == "custom.db"
    assert settings.web_dir == Path("public")
    assert settings.museum_path == Path("data/custom.json")
    assert settings.environment == "production"
    assert not settings.is_development


def test_settings_uses_defaults_and_empty_key_is_none(tmp_path: Path) -> None:
    settings = Settings.from_env(tmp_path / "absent.env")

    assert settings.llm_api_key is None
    assert settings.llm_base_url == "https://api.deepseek.com/v1"
    assert settings.llm_model == "deepseek-chat"
    assert settings.admin_user == "admin"
    assert settings.db_path == "museum.db"
    assert settings.web_dir == Path("web")
    assert settings.museum_path == Path("data/museum.json")
    assert settings.environment == "development"
    assert settings.is_development


def test_settings_generates_password_when_missing(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr("app.config.secrets.token_urlsafe", lambda size: f"generated-{size}")

    with caplog.at_level(logging.WARNING, logger="museum.config"):
        settings = Settings.from_env(tmp_path / "absent.env")

    assert settings.admin_password == "generated-12"
    assert "generated-12" in caplog.text


def test_settings_secrets_keep_only_long_values(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("LLM_API_KEY", "abc")
    monkeypatch.setenv("ADMIN_PASSWORD", "long-password")

    settings = Settings.from_env(tmp_path / "absent.env")

    assert settings.secrets() == ("long-password",)


def test_settings_secrets_include_long_llm_key(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("LLM_API_KEY", "sk-long")
    monkeypatch.setenv("ADMIN_PASSWORD", "long-password")

    settings = Settings.from_env(tmp_path / "absent.env")

    assert settings.secrets() == ("sk-long", "long-password")


def test_dotenv_loads_comments_quotes_and_skips_invalid_lines(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            (
                "# comment",
                "",
                "ADMIN_USER='quoted user'",
                'ADMIN_PASSWORD="quoted-password"',
                "MUSEUM_DB_PATH=./from-file.db",
                "NO_EQUALS",
                "=ignored-key",
                "MUSEUM_ENV=staging",
            )
        ),
        encoding="utf-8",
    )

    settings = Settings.from_env(env_file)

    assert settings.admin_user == "quoted user"
    assert settings.admin_password == "quoted-password"
    assert settings.db_path == "./from-file.db"
    assert settings.environment == "staging"
    assert os.environ.get("NO_EQUALS") is None


def test_dotenv_does_not_override_existing_environment(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("ADMIN_USER=from-file\n", encoding="utf-8")
    monkeypatch.setenv("ADMIN_USER", "from-process")

    settings = Settings.from_env(env_file)

    assert settings.admin_user == "from-process"


def test_dotenv_ignores_unreadable_path(tmp_path: Path) -> None:
    settings = Settings.from_env(tmp_path)

    assert settings.admin_user == "admin"
