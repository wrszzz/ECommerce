"""Polite, low-volume fetching of public amazon.com.au pages.

Rules built in (see README "合规与风险"):
- one page at a time, random 8-15 s pause between pages (configurable, never below 3 s)
- a daily page cap (default 150)
- stop immediately when Amazon shows a robot check; never try to solve or bypass it
"""

from __future__ import annotations

import random
import time
import urllib.parse
from collections.abc import Callable
from datetime import date

import requests

from .config import MARKETPLACE_HOST, Settings
from .parse import is_captcha

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
    ),
    "Accept-Language": "en-AU,en;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}


class FetchError(Exception):
    pass


class BlockedError(FetchError):
    """Amazon served a robot check / refused the request. Stop for today."""


class LimitReached(FetchError):
    pass


def search_url(keyword: str, page: int = 1) -> str:
    q = urllib.parse.urlencode({"k": keyword, **({"page": page} if page > 1 else {})})
    return f"https://{MARKETPLACE_HOST}/s?{q}"


def product_url(asin: str) -> str:
    return f"https://{MARKETPLACE_HOST}/dp/{asin}"


class Fetcher:
    """Fetches pages with pauses and a daily cap. `counter` persists the daily count (db)."""

    def __init__(
        self,
        settings: Settings,
        get_count: Callable[[str], int],
        add_count: Callable[[str], None],
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.s = settings
        self._get_count = get_count
        self._add_count = add_count
        self._sleep = sleep
        self._last = 0.0
        self._session: requests.Session | None = None

    # -- helpers
    def remaining_today(self) -> int:
        return max(0, self.s.daily_page_limit - self._get_count(date.today().isoformat()))

    def _wait(self) -> None:
        if self._last:
            gap = random.uniform(self.s.min_delay_s, self.s.max_delay_s)
            elapsed = time.monotonic() - self._last
            if elapsed < gap:
                self._sleep(gap - elapsed)

    def get(self, url: str) -> str:
        if not self.s.can_fetch:
            raise FetchError("自动读取已关闭（FETCH_MODE=off），请用“导入已保存页面”。")
        if self.remaining_today() <= 0:
            raise LimitReached(f"今天已读取 {self.s.daily_page_limit} 个页面，达到上限，明天再试。")
        self._wait()
        html = self._get_browser(url) if self.s.fetch_mode == "browser" else self._get_requests(url)
        self._last = time.monotonic()
        self._add_count(date.today().isoformat())
        if is_captcha(html):
            raise BlockedError(
                "亚马逊弹出了机器人验证，已自动停止。建议：今天不要再读取；"
                "或改用浏览器模式（FETCH_MODE=browser）；或在浏览器里打开页面另存为后导入。"
            )
        return html

    def _get_requests(self, url: str) -> str:
        if self._session is None:
            self._session = requests.Session()
            self._session.headers.update(HEADERS)
        try:
            r = self._session.get(url, timeout=30)
        except requests.RequestException as e:
            raise FetchError(f"网络错误：{e}") from e
        if r.status_code in (503, 429):
            raise BlockedError(f"亚马逊拒绝了请求（HTTP {r.status_code}），已停止。今天先别再读取。")
        if r.status_code == 404:
            raise FetchError("页面不存在（404），ASIN 可能写错或商品已下架。")
        if r.status_code >= 400:
            raise FetchError(f"HTTP {r.status_code}")
        r.encoding = r.encoding or "utf-8"
        return r.text

    def _get_browser(self, url: str) -> str:
        """Use the Chrome/Edge already installed on this computer (needs `pip install playwright`).

        A fresh browser per page: slower, but safe with Streamlit's threads, and the pause between
        pages is much longer than the start-up time anyway.
        """
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as e:
            raise FetchError("浏览器模式需要先安装：pip install -r requirements-browser.txt") from e
        with sync_playwright() as pw:
            browser, last_err = None, None
            for channel in ("chrome", "msedge", None):
                try:
                    browser = pw.chromium.launch(channel=channel, headless=True)
                    break
                except Exception as e:  # noqa: BLE001 - try the next installed browser
                    last_err = e
            if browser is None:
                raise FetchError(f"找不到 Chrome/Edge 浏览器：{last_err}")
            try:
                page = browser.new_page(
                    locale="en-AU",
                    user_agent=HEADERS["User-Agent"],
                    extra_http_headers={"Accept-Language": HEADERS["Accept-Language"]},
                )
                resp = page.goto(url, wait_until="domcontentloaded", timeout=45_000)
                if resp is not None and resp.status in (503, 429):
                    raise BlockedError(f"亚马逊拒绝了请求（HTTP {resp.status}），已停止。")
                return page.content()
            except FetchError:
                raise
            except Exception as e:  # noqa: BLE001
                raise FetchError(f"浏览器读取失败：{e}") from e
            finally:
                browser.close()

    def close(self) -> None:
        if self._session is not None:
            self._session.close()
            self._session = None
