"""Settings read from environment variables / the .env file."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

MARKETPLACE_HOST = "www.amazon.com.au"
SPAPI_MARKETPLACE_ID_AU = "A39IBJ37TRP1C6"
SPAPI_ENDPOINT_FE = "https://sellingpartnerapi-fe.amazon.com"


def _get(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def _num(name: str, default: float) -> float:
    try:
        return float(_get(name, str(default)))
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    fetch_mode: str  # "requests" | "browser" | "off"
    min_delay_s: float
    max_delay_s: float
    daily_page_limit: int
    spapi_client_id: str
    spapi_client_secret: str
    spapi_refresh_token: str
    db_path: Path

    @property
    def can_fetch(self) -> bool:
        return self.fetch_mode in ("requests", "browser")

    @property
    def has_spapi(self) -> bool:
        return bool(self.spapi_client_id and self.spapi_client_secret and self.spapi_refresh_token)


def load_settings() -> Settings:
    mode = _get("FETCH_MODE", "requests").lower()
    if mode not in ("requests", "browser", "off"):
        mode = "requests"
    min_d = max(3.0, _num("MIN_DELAY_SECONDS", 8))  # never faster than 3 s per page
    max_d = max(min_d, _num("MAX_DELAY_SECONDS", 15))
    return Settings(
        fetch_mode=mode,
        min_delay_s=min_d,
        max_delay_s=max_d,
        daily_page_limit=int(_num("DAILY_PAGE_LIMIT", 150)),
        spapi_client_id=_get("SPAPI_CLIENT_ID"),
        spapi_client_secret=_get("SPAPI_CLIENT_SECRET"),
        spapi_refresh_token=_get("SPAPI_REFRESH_TOKEN"),
        db_path=Path(_get("RADAR_DB_PATH") or (ROOT / "data" / "radar.db")),
    )
