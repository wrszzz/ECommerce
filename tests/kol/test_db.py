from datetime import date

import pytest

from kol import db


@pytest.fixture
def conn():
    return db.connect(":memory:")


def test_upsert_keeps_status_on_refresh(conn):
    db.upsert(conn, "c", "milo", {"followers": 100, "emails": ["a@b.com"], "score": 50})
    db.set_status(conn, "c", "milo", "已回复", "likes it")
    db.upsert(conn, "c", "milo", {"followers": 200, "emails": [], "score": 60})
    [row] = db.list_influencers(conn, "c")
    assert row["followers"] == 200 and row["status"] == "已回复" and row["notes"] == "likes it"
    assert row["emails"] == []


def test_campaigns_are_separate(conn):
    db.upsert(conn, "a", "milo", {"score": 1})
    db.upsert(conn, "b", "milo", {"score": 2})
    db.save_campaign(conn, "c", "prod", "brand", ["x"])
    assert db.campaigns(conn) == ["a", "b", "c"]
    assert db.get_campaign(conn, "c")["hashtags"] == ["x"]
    assert db.get_campaign(conn, "zzz") is None


def test_list_sorted_by_score(conn):
    db.upsert(conn, "c", "low", {"score": 10})
    db.upsert(conn, "c", "high", {"score": 90})
    assert [r["username"] for r in db.list_influencers(conn, "c")] == ["high", "low"]


def test_log_outreach_sets_contacted_and_follow_up(conn):
    db.upsert(conn, "c", "milo", {"score": 1})
    db.log_outreach(conn, "c", "milo", "email", "Hi", "Body", today=date(2026, 12, 28))
    [row] = db.list_influencers(conn, "c")
    assert row["status"] == "已联系"
    assert row["last_contact"] == "2026-12-28"
    assert row["next_follow_up"] == "2027-01-02"  # crosses year end
    assert len(db.outreach_history(conn, "c", "milo")) == 1


def test_log_outreach_does_not_downgrade_status(conn):
    db.upsert(conn, "c", "milo", {"score": 1})
    db.set_status(conn, "c", "milo", "洽谈中")
    db.log_outreach(conn, "c", "milo", "dm", "", "x", today=date(2026, 12, 1))
    assert db.list_influencers(conn, "c")[0]["status"] == "洽谈中"


def test_due_follow_ups(conn):
    db.upsert(conn, "c", "a", {"score": 1})
    db.upsert(conn, "c", "b", {"score": 1})
    db.log_outreach(conn, "c", "a", "email", "", "", today=date(2026, 12, 1))
    db.log_outreach(conn, "c", "b", "email", "", "", today=date(2026, 12, 1))
    db.set_status(conn, "c", "b", "已回复")
    assert db.due_follow_ups(conn, "c", today=date(2026, 12, 5)) == []
    assert [r["username"] for r in db.due_follow_ups(conn, "c", today=date(2026, 12, 6))] == ["a"]


def test_set_status_rejects_unknown(conn):
    with pytest.raises(ValueError):
        db.set_status(conn, "c", "x", "spam")
