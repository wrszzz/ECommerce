"""Official Instagram Graph API client (no scraping).

Uses two Meta-approved features that work with your own Instagram
Business/Creator account:

* Hashtag Search  - find top/recent public posts for a hashtag
  (limit: 30 different hashtags per rolling 7 days).
* Business Discovery - read public profile + recent posts of another
  Business/Creator account by username (personal accounts can't be read).

Docs: https://developers.facebook.com/docs/instagram-platform/
"""

from __future__ import annotations

import requests

from .config import Settings

MEDIA_FIELDS = "id,caption,like_count,comments_count,permalink,media_type,timestamp"


class InstagramError(RuntimeError):
    pass


class InstagramClient:
    def __init__(self, settings: Settings, session: requests.Session | None = None):
        self.s = settings
        self.http = session or requests.Session()
        self.base = f"https://graph.facebook.com/{settings.graph_api_version}"

    def _get(self, path: str, params: dict) -> dict:
        params = {**params, "access_token": self.s.ig_access_token}
        resp = self.http.get(f"{self.base}/{path}", params=params, timeout=30)
        data = resp.json() if resp.content else {}
        if resp.status_code != 200 or "error" in data:
            err = data.get("error", {})
            msg = err.get("message") or f"HTTP {resp.status_code}"
            raise InstagramError(msg)
        return data

    def hashtag_id(self, tag: str) -> str:
        tag = tag.lstrip("#").strip().lower()
        data = self._get("ig_hashtag_search", {"user_id": self.s.ig_user_id, "q": tag})
        items = data.get("data") or []
        if not items:
            raise InstagramError(f"找不到标签 #{tag}")
        return items[0]["id"]

    def hashtag_media(self, tag: str, kind: str = "top_media", limit: int = 50) -> list[dict]:
        """Return public posts for a hashtag. kind = 'top_media' or 'recent_media'."""
        tag = tag.lstrip("#").strip().lower()
        hid = self.hashtag_id(tag)
        data = self._get(
            f"{hid}/{kind}",
            {"user_id": self.s.ig_user_id, "fields": MEDIA_FIELDS, "limit": limit},
        )
        posts = data.get("data") or []
        for p in posts:
            p["hashtag"] = tag
        return posts

    def profile(self, username: str, media_limit: int = 12) -> dict:
        """Business Discovery: public profile + recent posts of a Business/Creator account."""
        fields = (
            f"business_discovery.username({username})"
            "{username,name,biography,website,followers_count,follows_count,"
            f"media_count,profile_picture_url,media.limit({media_limit}){{{MEDIA_FIELDS}}}}}"
        )
        data = self._get(self.s.ig_user_id, {"fields": fields})
        bd = data.get("business_discovery")
        if not bd:
            raise InstagramError(f"@{username} 不是商业/创作者账号，或不存在")
        bd["media"] = (bd.get("media") or {}).get("data", [])
        return bd
