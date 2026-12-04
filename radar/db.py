"""SQLite storage: products, their snapshots over time, keyword searches and their results."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
    asin TEXT PRIMARY KEY,
    title TEXT,
    brand TEXT,
    category_path TEXT,
    date_first_available TEXT,
    weight TEXT,
    dimensions TEXT,
    image TEXT,
    tracked INTEGER NOT NULL DEFAULT 0,
    group_name TEXT,
    notes TEXT,
    demo INTEGER NOT NULL DEFAULT 0,
    first_seen TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    asin TEXT NOT NULL REFERENCES products(asin),
    ts TEXT NOT NULL,
    price REAL, rrp REAL, rating REAL, reviews INTEGER,
    bsr INTEGER, bsr_category TEXT, sub_rank INTEGER, sub_category TEXT,
    bought_past_month INTEGER,
    seller TEXT, ships_from TEXT, fba INTEGER, availability TEXT,
    source TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_snap_asin_ts ON snapshots(asin, ts);
CREATE TABLE IF NOT EXISTS keyword_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    keyword TEXT NOT NULL,
    ts TEXT NOT NULL,
    total_text TEXT,
    source TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS keyword_results (
    run_id INTEGER NOT NULL REFERENCES keyword_runs(id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    asin TEXT NOT NULL,
    title TEXT, sponsored INTEGER, price REAL, rrp REAL, rating REAL, reviews INTEGER,
    bought_past_month INTEGER
);
CREATE TABLE IF NOT EXISTS fetch_log (
    day TEXT PRIMARY KEY,
    pages INTEGER NOT NULL DEFAULT 0
);
"""

SNAP_FIELDS = (
    "price", "rrp", "rating", "reviews", "bsr", "bsr_category", "sub_rank", "sub_category",
    "bought_past_month", "seller", "ships_from", "fba", "availability",
)
PRODUCT_FIELDS = ("title", "brand", "category_path", "date_first_available", "weight", "dimensions", "image")


def now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S")


def connect(path: Path | str) -> sqlite3.Connection:
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    return conn


# --------------------------------------------------------------------------- products
def upsert_product(conn, asin: str, data: dict, *, demo: bool = False) -> None:
    """Insert or update descriptive fields; empty values never overwrite existing ones."""
    cur = conn.execute("SELECT asin FROM products WHERE asin=?", (asin,)).fetchone()
    vals = {k: data.get(k) for k in PRODUCT_FIELDS if data.get(k) not in (None, "")}
    if cur is None:
        cols = ["asin", "first_seen", "demo", *vals]
        conn.execute(
            f"INSERT INTO products ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
            [asin, now(), int(demo), *vals.values()],
        )
    elif vals:
        sets = ",".join(f"{k}=?" for k in vals)
        conn.execute(f"UPDATE products SET {sets} WHERE asin=?", [*vals.values(), asin])
    conn.commit()


def add_snapshot(conn, asin: str, data: dict, source: str, ts: str | None = None) -> None:
    vals = []
    for k in SNAP_FIELDS:
        v = data.get(k)
        vals.append(int(v) if isinstance(v, bool) else v)
    conn.execute(
        f"INSERT INTO snapshots (asin, ts, source, {','.join(SNAP_FIELDS)}) "
        f"VALUES (?,?,?,{','.join('?' * len(SNAP_FIELDS))})",
        [asin, ts or now(), source, *vals],
    )
    conn.commit()


def set_tracked(conn, asin: str, tracked: bool, group_name: str | None = None) -> None:
    conn.execute(
        "UPDATE products SET tracked=?, group_name=COALESCE(?, group_name) WHERE asin=?",
        (int(tracked), group_name, asin),
    )
    conn.commit()


def set_notes(conn, asin: str, notes: str) -> None:
    conn.execute("UPDATE products SET notes=? WHERE asin=?", (notes, asin))
    conn.commit()


def tracked_products(conn, include_demo: bool = True) -> list[dict]:
    """Tracked products with their latest snapshot and the snapshot ~7 days earlier."""
    q = """
    SELECT p.*, s.ts, s.price, s.rrp, s.rating, s.reviews, s.bsr, s.bsr_category, s.sub_rank,
           s.sub_category, s.bought_past_month, s.seller, s.ships_from, s.fba, s.availability
    FROM products p
    LEFT JOIN snapshots s ON s.id = (SELECT id FROM snapshots WHERE asin=p.asin ORDER BY ts DESC, id DESC LIMIT 1)
    WHERE p.tracked=1
    """
    if not include_demo:
        q += " AND p.demo=0"
    rows = [dict(r) for r in conn.execute(q + " ORDER BY p.group_name, p.asin")]
    for r in rows:
        old = conn.execute(
            "SELECT reviews, bsr, price FROM snapshots WHERE asin=? AND ts <= datetime(?, '-6 days') "
            "ORDER BY ts DESC LIMIT 1",
            (r["asin"], r["ts"] or now()),
        ).fetchone()
        r["reviews_7d_ago"] = old["reviews"] if old else None
        r["bsr_7d_ago"] = old["bsr"] if old else None
        r["price_7d_ago"] = old["price"] if old else None
    return rows


def history(conn, asin: str) -> list[dict]:
    return [dict(r) for r in conn.execute("SELECT * FROM snapshots WHERE asin=? ORDER BY ts", (asin,))]


def product(conn, asin: str) -> dict | None:
    r = conn.execute("SELECT * FROM products WHERE asin=?", (asin,)).fetchone()
    return dict(r) if r else None


def calibration_points(conn) -> list[dict]:
    """(bsr, category, bought) pairs from product-page snapshots, for the sales model."""
    q = """
    SELECT bsr, bsr_category, bought_past_month FROM snapshots
    WHERE bsr IS NOT NULL AND bought_past_month IS NOT NULL AND source != 'demo'
    """
    return [dict(r) for r in conn.execute(q)]


# --------------------------------------------------------------------------- keywords
def add_keyword_run(conn, keyword: str, parsed: dict, source: str, ts: str | None = None) -> int:
    cur = conn.execute(
        "INSERT INTO keyword_runs (keyword, ts, total_text, source) VALUES (?,?,?,?)",
        (keyword.strip().lower(), ts or now(), parsed.get("total_text"), source),
    )
    run_id = cur.lastrowid
    for r in parsed["results"]:
        conn.execute(
            "INSERT INTO keyword_results (run_id, position, asin, title, sponsored, price, rrp, rating, "
            "reviews, bought_past_month) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (run_id, r["position"], r["asin"], r.get("title"), int(bool(r.get("sponsored"))),
             r.get("price"), r.get("rrp"), r.get("rating"), r.get("reviews"), r.get("bought_past_month")),
        )
    conn.commit()
    return run_id


def keyword_runs(conn) -> list[dict]:
    q = """
    SELECT r.*, (SELECT COUNT(*) FROM keyword_results WHERE run_id=r.id) AS n
    FROM keyword_runs r ORDER BY r.ts DESC, r.id DESC
    """
    return [dict(r) for r in conn.execute(q)]


def keyword_results(conn, run_id: int) -> list[dict]:
    return [
        dict(r)
        for r in conn.execute("SELECT * FROM keyword_results WHERE run_id=? ORDER BY position", (run_id,))
    ]


def delete_keyword_run(conn, run_id: int) -> None:
    conn.execute("DELETE FROM keyword_runs WHERE id=?", (run_id,))
    conn.commit()


# --------------------------------------------------------------------------- fetch counter
def fetch_count(conn, day: str) -> int:
    r = conn.execute("SELECT pages FROM fetch_log WHERE day=?", (day,)).fetchone()
    return r["pages"] if r else 0


def add_fetch(conn, day: str) -> None:
    conn.execute(
        "INSERT INTO fetch_log (day, pages) VALUES (?,1) ON CONFLICT(day) DO UPDATE SET pages=pages+1", (day,)
    )
    conn.commit()


def clear_demo(conn) -> None:
    conn.execute("DELETE FROM snapshots WHERE asin IN (SELECT asin FROM products WHERE demo=1)")
    conn.execute("DELETE FROM products WHERE demo=1")
    conn.execute("DELETE FROM keyword_runs WHERE source='demo'")
    conn.commit()
