"""Settings read from environment variables / the .env file."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _get(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


@dataclass(frozen=True)
class Settings:
    anthropic_api_key: str
    claude_model: str
    ig_access_token: str
    ig_user_id: str
    graph_api_version: str
    smtp_host: str
    smtp_port: int
    smtp_user: str
    smtp_password: str
    sender_name: str
    db_path: Path

    @property
    def has_ai(self) -> bool:
        return bool(self.anthropic_api_key)

    @property
    def has_instagram(self) -> bool:
        return bool(self.ig_access_token and self.ig_user_id)

    @property
    def has_email(self) -> bool:
        return bool(self.smtp_host and self.smtp_user and self.smtp_password)


def load_settings() -> Settings:
    port = _get("SMTP_PORT", "587")
    return Settings(
        anthropic_api_key=_get("ANTHROPIC_API_KEY"),
        claude_model=_get("CLAUDE_MODEL", "claude-opus-5-5"),
        ig_access_token=_get("IG_ACCESS_TOKEN"),
        ig_user_id=_get("IG_USER_ID"),
        graph_api_version=_get("GRAPH_API_VERSION", "v23.0"),
        smtp_host=_get("SMTP_HOST", "smtp.gmail.com"),
        smtp_port=int(port) if port.isdigit() else 587,
        smtp_user=_get("SMTP_USER"),
        smtp_password=_get("SMTP_PASSWORD"),
        sender_name=_get("SENDER_NAME", "Joseph"),
        db_path=Path(_get("KOL_DB_PATH") or (ROOT / "data" / "kol.db")),
    )
