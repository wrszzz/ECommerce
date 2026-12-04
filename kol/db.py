"""SQLite storage: influencers, their analysis, and the outreach log."""

from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

STATUSES = ["待联系", "已联系", "已回复", "洽谈中", "已合作", "已发布", "不合适"]
FOLLOW_UP_DAYS = 5

SCHEMA = """
CREATE TABLE IF NOT EXISTS influencers (
    username TEXT NOT NULL,
    campaign TEXT NOT NULL,
    name TEXT, biography TEXT, website TEXT,
    followers INTEGER, following INTEGER, media_count INTEGER,
    engagement REAL, tier TEXT, emails TEXT, au_signals TEXT,
    niche TEXT, summary_zh TEXT, fit_score INTEGER, fit_reason_zh TEXT,
    located_au TEXT, is_brand INTEGER, red_flags TEXT,
    score REAL, source TEXT,
    status TEXT NOT NULL DEFAULT '待联系',
    last_contact TEXT, next_follow_up TEXT, notes TEXT,
    updated_at TEXT,
    PRIMARY KEY (username, campaign)
);
CREATE TABLE IF NOT EXISTS campaigns (
    name TEXT PRIMARY KEY, product TEXT, brand TEXT, hashtags TEXT
);
CREATE TABLE IF NOT EXISTS outreach (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL, campaign TEXT NOT NULL,
    channel TEXT, subject TEXT, body TEXT, sent_at TEXT
);
"""

FIELDS = [
    "name", "biography", "website", "followers", "following", "media_count",
    "engagement", "tier", "emails", "au_signals", "niche", "summary_zh",
    "fit_score", "fit_reason_zh", "located_au", "is_brand", "red_flags",
    "score", "source",
]


def connect(path: Path | str) -> sqlite3.Connection:
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def upsert(conn: sqlite3.Connection, campaign: str, username: str, data: dict) -> None:
    """Insert or refresh an influencer. Keeps status / notes / contact dates."""
    values = {k: data.get(k) for k in FIELDS}
    for k in ("emails", "au_signals", "red_flags"):
        if isinstance(values[k], list):
            values[k] = json.dumps(values[k], ensure_ascii=False)
    if isinstance(values["is_brand"], bool):
        values["is_brand"] = int(values["is_brand"])
    cols = ", ".join(FIELDS)
    marks = ", ".join("?" for _ in FIELDS)
    updates = ", ".join(f"{k}=excluded.{k}" for k in FIELDS)
    conn.execute(
        f"INSERT INTO influencers (username, campaign, {cols}, updated_at) "
        f"VALUES (?, ?, {marks}, ?) "
        f"ON CONFLICT(username, campaign) DO UPDATE SET {updates}, updated_at=excluded.updated_at",
        [username, campaign, *values.values(), _now()],
    )
    conn.commit()


def save_campaign(conn: sqlite3.Connection, name: str, product: str, brand: str,
                  hashtags: list[str]) -> None:
    conn.execute(
        "INSERT INTO campaigns (name, product, brand, hashtags) VALUES (?, ?, ?, ?) "
        "ON CONFLICT(name) DO UPDATE SET product=excluded.product, brand=excluded.brand, "
        "hashtags=excluded.hashtags",
        (name, product, brand, json.dumps(hashtags, ensure_ascii=False)),
    )
    conn.commit()


def get_campaign(conn: sqlite3.Connection, name: str) -> dict | None:
    r = conn.execute("SELECT * FROM campaigns WHERE name=?", (name,)).fetchone()
    if not r:
        return None
    d = dict(r)
    d["hashtags"] = json.loads(d["hashtags"] or "[]")
    return d


def campaigns(conn: sqlite3.Connection) -> list[str]:
    rows = conn.execute(
        "SELECT name FROM campaigns UNION SELECT DISTINCT campaign FROM influencers ORDER BY 1"
    ).fetchall()
    return [r[0] for r in rows]


def list_influencers(conn: sqlite3.Connection, campaign: str) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM influencers WHERE campaign=? ORDER BY score DESC, followers DESC",
        (campaign,),
    ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        for k in ("emails", "au_signals", "red_flags"):
            try:
                d[k] = json.loads(d[k]) if d[k] else []
            except (TypeError, json.JSONDecodeError):
                d[k] = []
        out.append(d)
    return out


def set_status(conn: sqlite3.Connection, campaign: str, username: str, status: str,
               notes: str | None = None) -> None:
    if status not in STATUSES:
        raise ValueError(f"unknown status {status}")
    if notes is None:
        conn.execute("UPDATE influencers SET status=?, updated_at=? WHERE username=? AND campaign=?",
                     (status, _now(), username, campaign))
    else:
        conn.execute(
            "UPDATE influencers SET status=?, notes=?, updated_at=? WHERE username=? AND campaign=?",
            (status, notes, _now(), username, campaign))
    conn.commit()


def log_outreach(conn: sqlite3.Connection, campaign: str, username: str, channel: str,
                 subject: str, body: str, today: date | None = None) -> None:
    """Record a sent message, mark as 已联系 and schedule a follow-up."""
    today = today or date.today()
    conn.execute(
        "INSERT INTO outreach (username, campaign, channel, subject, body, sent_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (username, campaign, channel, subject, body, _now()),
    )
    conn.execute(
        "UPDATE influencers SET status=CASE WHEN status='待联系' THEN '已联系' ELSE status END, "
        "last_contact=?, next_follow_up=?, updated_at=? WHERE username=? AND campaign=?",
        (today.isoformat(), (today + timedelta(days=FOLLOW_UP_DAYS)).isoformat(), _now(),
         username, campaign),
    )
    conn.commit()


def outreach_history(conn: sqlite3.Connection, campaign: str, username: str) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM outreach WHERE campaign=? AND username=? ORDER BY id DESC",
        (campaign, username),
    ).fetchall()
    return [dict(r) for r in rows]


def due_follow_ups(conn: sqlite3.Connection, campaign: str, today: date | None = None) -> list[dict]:
    """Influencers contacted but not replied whose follow-up date has arrived."""
    today = today or date.today()
    return [
        i for i in list_influencers(conn, campaign)
        if i["status"] == "已联系" and i["next_follow_up"] and i["next_follow_up"] <= today.isoformat()
    ]
