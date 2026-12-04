"""Glue between fetching/parsing/demo and the database."""

from __future__ import annotations

import re
from collections.abc import Callable

from . import db, demo
from .analysis import organic_unique
from .fetch import BlockedError, Fetcher, LimitReached, product_url, search_url
from .parse import ASIN_RE, is_captcha, parse_product, parse_search

Progress = Callable[[str], None]


def _noop(_: str) -> None:
    pass


def parse_asins(text: str) -> list[str]:
    """Pull ASINs out of free text or Amazon links, de-duplicated, order kept."""
    out: list[str] = []
    for tok in re.findall(r"(?<![A-Za-z0-9])([A-Za-z0-9]{10})(?![A-Za-z0-9])", text or ""):
        t = tok.upper()
        if ASIN_RE.match(t) and (t.startswith("B0") or t.startswith("DEMO") or t.isdigit()) and t not in out:
            out.append(t)
    return out


def save_product(conn, asin: str, data: dict, source: str, demo_flag: bool = False) -> None:
    db.upsert_product(conn, asin, data, demo=demo_flag)
    db.add_snapshot(conn, asin, data, source)


def run_keyword(
    conn, keyword: str, *, fetcher: Fetcher | None, demo_mode: bool, deep: int = 0,
    progress: Progress = _noop,
) -> tuple[int, list[str]]:
    """Read page 1 of a search, save it, optionally read the top `deep` organic product pages.

    Returns (run_id, warnings). Raises FetchError if the search page itself can't be read.
    """
    warnings: list[str] = []
    keyword = " ".join(keyword.lower().split())
    progress(f"读取搜索结果：{keyword}")
    if demo_mode:
        parsed, source = demo.search(keyword), "demo"
    else:
        parsed, source = parse_search(fetcher.get(search_url(keyword))), "web"
        if not parsed["results"]:
            warnings.append("搜索页没有解析出商品，可能亚马逊改了页面结构，请把页面另存为后发给开发者检查。")
    run_id = db.add_keyword_run(conn, keyword, parsed, source)
    for r in parsed["results"]:
        db.upsert_product(conn, r["asin"], r, demo=demo_mode)

    for i, card in enumerate(organic_unique(parsed["results"])[:deep], start=1):
        progress(f"读取商品详情 {i}/{deep}：{card['asin']}")
        try:
            refresh_product(conn, card["asin"], fetcher=fetcher, demo_mode=demo_mode, card=card)
        except (BlockedError, LimitReached) as e:
            warnings.append(str(e))
            break
        except Exception as e:  # noqa: BLE001 - one bad page shouldn't lose the rest
            warnings.append(f"{card['asin']}：{e}")
    return run_id, warnings


def refresh_product(conn, asin: str, *, fetcher: Fetcher | None, demo_mode: bool, card: dict | None = None,
                    spapi=None) -> dict:
    """Read one product (demo / SP-API / web page), save a snapshot, return the data."""
    if demo_mode or asin.startswith("DEMO"):
        data, source = demo.product(asin, card), "demo"
    elif spapi is not None:
        data, source = spapi.product(asin), "spapi"
    else:
        data, source = parse_product(fetcher.get(product_url(asin)), asin), "web"
        if not data.get("title"):
            raise ValueError("详情页没有解析出标题，可能商品已下架或页面结构变了。")
    save_product(conn, asin, data, source, demo_flag=asin.startswith("DEMO"))
    return data


def refresh_tracked(conn, *, fetcher: Fetcher | None, spapi=None, progress: Progress = _noop) -> tuple[int, list[str]]:
    rows = db.tracked_products(conn)
    ok, warnings = 0, []
    for i, r in enumerate(rows, start=1):
        progress(f"更新 {i}/{len(rows)}：{r['asin']}")
        try:
            refresh_product(conn, r["asin"], fetcher=fetcher, demo_mode=False, spapi=spapi)
            ok += 1
        except (BlockedError, LimitReached) as e:
            warnings.append(str(e))
            break
        except Exception as e:  # noqa: BLE001
            warnings.append(f"{r['asin']}：{e}")
    return ok, warnings


def import_html(conn, html: str, keyword: str | None = None) -> str:
    """Import a page saved from the browser (Ctrl+S / Cmd+S). Returns a short description."""
    if is_captcha(html):
        raise ValueError("这个文件是亚马逊的机器人验证页，不是商品页面。")
    if 's-search-result' in html:
        parsed = parse_search(html)
        if not parsed["results"]:
            raise ValueError("看起来是搜索页，但没解析出商品。")
        kw = keyword
        if not kw:
            m = re.search(r"<title>\s*Amazon\.com\.au\s*:\s*([^<]+?)\s*</title>", html, re.I)
            kw = m.group(1).strip() if m else "（导入的搜索页）"
        run_id = db.add_keyword_run(conn, kw, parsed, "import")
        for r in parsed["results"]:
            db.upsert_product(conn, r["asin"], r)
        return f"搜索页「{kw}」：{len(parsed['results'])} 个商品（记录 #{run_id}）"
    data = parse_product(html)
    if not data.get("asin") or not data.get("title"):
        raise ValueError("没有识别出亚马逊商品页或搜索页。请在浏览器里打开页面后，用“另存为 → 网页，完整”保存。")
    save_product(conn, data["asin"], data, "import")
    return f"商品页 {data['asin']}：{(data['title'] or '')[:60]}"
