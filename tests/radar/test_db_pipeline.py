from datetime import date
from pathlib import Path

import pytest

from radar import db, demo, pipeline
from radar.config import Settings
from radar.fetch import BlockedError, Fetcher, FetchError, LimitReached, product_url, search_url

FIX = Path(__file__).parent / "fixtures"


def settings(**kw) -> Settings:
    base = dict(fetch_mode="requests", min_delay_s=8, max_delay_s=15, daily_page_limit=5,
                spapi_client_id="", spapi_client_secret="", spapi_refresh_token="", db_path=Path(":memory:"))
    base.update(kw)
    return Settings(**base)


@pytest.fixture
def conn():
    return db.connect(":memory:")


class FakeFetcher(Fetcher):
    """Serves fixture files instead of the network, through the real Fetcher.get() rules."""

    def __init__(self, conn, pages: dict[str, str], **kw):
        super().__init__(settings(**kw), lambda d: db.fetch_count(conn, d), lambda d: db.add_fetch(conn, d),
                         sleep=self._sleep_rec)
        self.pages = pages
        self.sleeps: list[float] = []

    def _sleep_rec(self, s):
        self.sleeps.append(s)

    def _get_requests(self, url):
        return self.pages[url]


def test_parse_asins():
    txt = "B07MH7JS5K\nhttps://www.amazon.com.au/Seat-Cover-Scratchproof/dp/B0CSFKDCY6/ref=sr_1\nb07mh7js5k junk"
    assert pipeline.parse_asins(txt) == ["B07MH7JS5K", "B0CSFKDCY6"]
    assert pipeline.parse_asins("") == []


def test_keyword_run_with_deep_scan(conn):
    pages = {
        search_url("dog car seat cover"): (FIX / "search_au.html").read_text(encoding="utf-8"),
        product_url("B0TESTAAA1"): (FIX / "product_table_au.html").read_text(encoding="utf-8"),
        product_url("B0TESTBBB2"): (FIX / "captcha.html").read_text(encoding="utf-8"),
    }
    f = FakeFetcher(conn, pages)
    run_id, warnings = pipeline.run_keyword(conn, "Dog Car Seat Cover", fetcher=f, demo_mode=False, deep=3)
    assert len(db.keyword_results(conn, run_id)) == 4
    assert db.keyword_runs(conn)[0]["keyword"] == "dog car seat cover"
    # first product page parsed and saved; second hit the robot check -> stopped, third never read
    assert db.history(conn, "B0TESTAAA1")[0]["bsr"] == 90
    assert db.history(conn, "B0TESTCCC3") == []
    assert len(warnings) == 1 and "机器人验证" in warnings[0]
    assert db.fetch_count(conn, date.today().isoformat()) == 3
    assert len(f.sleeps) == 2 and all(s > 0 for s in f.sleeps)  # paused between pages
    assert db.calibration_points(conn) == [{"bsr": 90, "bsr_category": "Pet Supplies", "bought_past_month": 300}]


def test_daily_limit(conn):
    f = FakeFetcher(conn, {"u": "<html></html>"}, daily_page_limit=2)
    f.get("u")
    f.get("u")
    with pytest.raises(LimitReached):
        f.get("u")


def test_fetch_off(conn):
    f = FakeFetcher(conn, {}, fetch_mode="off")
    with pytest.raises(FetchError):
        f.get("u")


def test_captcha_raises_blocked(conn):
    f = FakeFetcher(conn, {"u": (FIX / "captcha.html").read_text(encoding="utf-8")})
    with pytest.raises(BlockedError):
        f.get("u")


def test_tracking_and_seven_day_change(conn):
    db.upsert_product(conn, "B0TESTAAA1", {"title": "T"})
    db.set_tracked(conn, "B0TESTAAA1", True, "grp")
    db.add_snapshot(conn, "B0TESTAAA1", {"reviews": 100, "bsr": 500, "price": 40.0}, "web", "2026-11-01 00:00:00")
    db.add_snapshot(conn, "B0TESTAAA1", {"reviews": 130, "bsr": 300, "price": 38.0, "fba": True}, "web",
                    "2026-11-10 00:00:00")
    rows = db.tracked_products(conn)
    assert len(rows) == 1
    r = rows[0]
    assert r["reviews"] == 130 and r["reviews_7d_ago"] == 100 and r["bsr_7d_ago"] == 500 and r["fba"] == 1
    db.upsert_product(conn, "B0TESTAAA1", {"title": ""})  # empty never overwrites
    assert db.product(conn, "B0TESTAAA1")["title"] == "T"
    db.set_tracked(conn, "B0TESTAAA1", False)
    assert db.tracked_products(conn) == []


def test_import_html(conn):
    msg = pipeline.import_html(conn, (FIX / "search_au.html").read_text(encoding="utf-8"))
    assert "dog car seat cover" in msg
    msg = pipeline.import_html(conn, (FIX / "product_bullets_au.html").read_text(encoding="utf-8"))
    assert "B0TESTDDD4" in msg
    assert db.history(conn, "B0TESTDDD4")[0]["source"] == "import"
    with pytest.raises(ValueError):
        pipeline.import_html(conn, (FIX / "captcha.html").read_text(encoding="utf-8"))
    with pytest.raises(ValueError):
        pipeline.import_html(conn, "<html><body>hello</body></html>")


def test_demo_mode_end_to_end(conn):
    run_id, warnings = pipeline.run_keyword(conn, "weighted vest", fetcher=None, demo_mode=True, deep=3)
    assert warnings == []
    rs = db.keyword_results(conn, run_id)
    assert len(rs) > 30 and all(r["asin"].startswith("DEMO") for r in rs)
    assert any(r["sponsored"] for r in rs)
    n = demo.seed(conn, days=10)
    assert n == 6
    rows = db.tracked_products(conn)
    assert len(rows) == 6 and all(len(db.history(conn, r["asin"])) >= 11 for r in rows)
    assert db.calibration_points(conn) == []  # demo data never calibrates the model
    db.clear_demo(conn)
    assert db.tracked_products(conn) == [] and db.keyword_runs(conn) == []
