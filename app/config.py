"""Environment-backed settings with a tiny dependency-free .env reader."""

from __future__ import annotations

import logging
import os
import secrets
from dataclasses import dataclass
from pathlib import Path

DEFAULT_DB_PATH = "museum.db"
DEFAULT_WEB_DIR = "web"
DEFAULT_MUSEUM_PATH = "data/museum.json"
DEFAULT_LLM_BASE_URL = "https://api.deepseek.com/v1"
DEFAULT_LLM_MODEL = "deepseek-chat"
DEFAULT_ADMIN_USER = "admin"
DEFAULT_ENVIRONMENT = "development"

_logger = logging.getLogger("museum.config")


@dataclass(frozen=True, slots=True)
class Settings:
    """Runtime configuration, all values sourced from the environment."""

    llm_api_key: str | None
    llm_base_url: str
    llm_model: str
    admin_user: str
    admin_password: str
    db_path: str
    web_dir: Path
    museum_path: Path
    environment: str

    @classmethod
    def from_env(cls, env_file: str | Path = ".env") -> Settings:
        """Build settings from environment variables, loading .env if present."""
        _load_dotenv(env_file)
        password = os.environ.get("ADMIN_PASSWORD", "").strip()
        if not password:
            password = secrets.token_urlsafe(12)
            _logger.warning(
                "ADMIN_PASSWORD is not set; generated admin password for this run: %s",
                password,
            )
        return cls(
            llm_api_key=os.environ.get("LLM_API_KEY") or None,
            llm_base_url=os.environ.get("LLM_BASE_URL", DEFAULT_LLM_BASE_URL),
            llm_model=os.environ.get("LLM_MODEL", DEFAULT_LLM_MODEL),
            admin_user=os.environ.get("ADMIN_USER", DEFAULT_ADMIN_USER),
            admin_password=password,
            db_path=os.environ.get("MUSEUM_DB_PATH", DEFAULT_DB_PATH),
            web_dir=Path(os.environ.get("WEB_DIR", DEFAULT_WEB_DIR)),
            museum_path=Path(os.environ.get("MUSEUM_PATH", DEFAULT_MUSEUM_PATH)),
            environment=os.environ.get("MUSEUM_ENV", DEFAULT_ENVIRONMENT),
        )

    @property
    def is_development(self) -> bool:
        """Return whether the app runs in development mode."""
        return self.environment.lower() == "development"

    def secrets(self) -> tuple[str, ...]:
        """Return values that must be redacted from every log entry."""
        values = (self.llm_api_key or "", self.admin_password)
        return tuple(value for value in values if len(value) >= 4)


def _load_dotenv(path: str | Path) -> None:
    source = Path(path)
    if not source.is_file():
        return
    try:
        lines = source.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as exc:
        _logger.warning("cannot read %s: %s", source, exc)
        return
    for raw_line in lines:
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if key:
            os.environ.setdefault(key, value)
