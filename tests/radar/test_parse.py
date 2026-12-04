from pathlib import Path

import pytest

from radar import parse

FIX = Path(__file__).parent / "fixtures"


def read(name: str) -> str:
    return (FIX / name).read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "text,expected",
    [("$39.99", 39.99), ("$1,055.99", 1055.99), ("A$10.00 - A$20.00", 10.0), ("", None), (None, None),
     ("Currently unavailable", None)],
)
def test_parse_price(text, expected):
    assert parse.parse_price(text) == expected


@pytest.mark.parametrize(
    "text,expected",
    [("1,054 ratings", 1054), ("(1.2K)", 1200), ("(17)", 17), ("2M", 2_000_000), ("none", None), (None, None)],
)
def test_parse_count(text, expected):
    assert parse.parse_count(text) == expected


@pytest.mark.parametrize(
    "text,expected",
    [("300+ bought in past month", 300), ("1K+ bought in past month", 1000), ("50+ bought in past month", 50),
     ("2.5K+ bought in past month", 2500), ("bought recently", None), (None, None)],
)
def test_parse_bought(text, expected):
    assert parse.parse_bought(text) == expected


def test_parse_rank():
    assert parse.parse_rank("90 in Pet Supplies (See Top 100 in Pet Supplies)") == (90, "Pet Supplies")
    assert parse.parse_rank("#2,345 in Sports, Fitness & Outdoors") == (2345, "Sports, Fitness & Outdoors")
    assert parse.parse_rank("nothing here") is None


def test_search_page():
    out = parse.parse_search(read("search_au.html"))
    assert "9,000 results" in out["total_text"]
    rs = out["results"]
    assert [r["asin"] for r in rs] == ["B0TESTAAA1", "B0TESTAAA1", "B0TESTBBB2", "B0TESTCCC3"]
    first, organic, second, noprice = rs
    assert first["sponsored"] is True and organic["sponsored"] is False
    assert first["title"] == "Fictional Dog Seat Cover Waterproof"
    assert first["price"] == 39.99 and first["rating"] == 4.7 and first["reviews"] == 1261
    assert first["bought_past_month"] == 300
    assert second["price"] == 1055.99 and second["rrp"] == 1259.99
    assert second["bought_past_month"] == 1000 and second["reviews"] == 17
    assert noprice["price"] is None and noprice["rating"] is None and noprice["reviews"] == 5
    assert noprice["bought_past_month"] is None
    assert [r["position"] for r in rs] == [1, 2, 3, 4]


def test_product_table_layout():
    p = parse.parse_product(read("product_table_au.html"))
    assert p["asin"] == "B0TESTAAA1"
    assert p["title"] == "Fictional Dog Seat Cover, Waterproof Back Seat Hammock"
    assert p["brand"] == "TESTBRAND"
    assert p["price"] == 40.99 and p["rrp"] == 59.99
    assert p["rating"] == 4.7 and p["reviews"] == 1054
    assert (p["bsr"], p["bsr_category"]) == (90, "Pet Supplies")
    assert (p["sub_rank"], p["sub_category"]) == (1, "Dog Car Seat Covers")
    assert p["bought_past_month"] == 300
    assert p["seller"] == "TEST SELLER AU" and p["ships_from"] == "Amazon" and p["fba"] is True
    assert p["availability"] == "In stock"
    assert p["category_path"] == "Pet Supplies > Dogs > Seat Covers"
    assert p["date_first_available"] == "5 January 2019"
    assert p["weight"] == "1.2 kg"


def test_product_bullets_layout():
    p = parse.parse_product(read("product_bullets_au.html"))
    assert p["asin"] == "B0TESTDDD4"
    assert p["brand"] == "IRONTEST"
    assert p["price"] == 89.0 and p["reviews"] == 87 and p["rating"] == 4.3
    assert (p["bsr"], p["bsr_category"]) == (2345, "Sports, Fitness & Outdoors")
    assert (p["sub_rank"], p["sub_category"]) == (12, "Weighted Vests")
    assert p["date_first_available"] == "12 March 2024"
    assert p["bought_past_month"] is None and p["fba"] is None


def test_empty_and_captcha():
    assert parse.is_captcha(read("captcha.html"))
    assert not parse.is_captcha(read("search_au.html"))
    assert parse.parse_search("<html></html>") == {"total_text": "", "results": []}
    p = parse.parse_product("<html></html>", asin="B0XXXXXXXX")
    assert p["asin"] == "B0XXXXXXXX" and p["title"] is None and p["bsr"] is None
