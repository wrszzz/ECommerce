"""Command-line refresh for scheduled runs (Windows Task Scheduler / Mac cron or launchd).

    python -m radar.refresh              # update every tracked product
    python -m radar.refresh --keywords   # also re-read every keyword searched before
"""

from __future__ import annotations

import argparse
import sys

from . import db, pipeline
from .config import load_settings
from .fetch import BlockedError, Fetcher, FetchError, LimitReached


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Update tracked Amazon AU products")
    ap.add_argument("--keywords", action="store_true", help="also re-read saved keywords")
    args = ap.parse_args(argv)

    s = load_settings()
    conn = db.connect(s.db_path)
    fetcher = Fetcher(s, lambda d: db.fetch_count(conn, d), lambda d: db.add_fetch(conn, d))
    spapi = None
    if s.has_spapi:
        from .spapi import SpApiClient

        spapi = SpApiClient(s)
    try:
        ok, warnings = pipeline.refresh_tracked(conn, fetcher=fetcher, spapi=spapi, progress=print)
        print(f"已更新 {ok} 个商品")
        if args.keywords:
            kws = sorted({r["keyword"] for r in db.keyword_runs(conn) if r["source"] != "demo"})
            for kw in kws:
                try:
                    _, w = pipeline.run_keyword(conn, kw, fetcher=fetcher, demo_mode=False, progress=print)
                    warnings += w
                except (BlockedError, LimitReached) as e:
                    warnings.append(str(e))
                    break
                except FetchError as e:
                    warnings.append(f"{kw}：{e}")
        for w in warnings:
            print("提醒：", w)
    finally:
        fetcher.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
