from decimal import Decimal

import pytest

from radar.analysis import ProfitInput, market_summary, organic_unique, price_fit, profit, verdict


def card(pos, asin, price=40.0, reviews=100, bought=None, sponsored=False, title="Dog seat"):
    return {"position": pos, "asin": asin, "price": price, "reviews": reviews, "bought_past_month": bought,
            "sponsored": sponsored, "title": title, "rating": 4.5}


def test_organic_unique_drops_sponsored_and_duplicates():
    rs = [card(1, "A", sponsored=True), card(2, "A"), card(3, "B"), card(4, "A")]
    assert [r["asin"] for r in organic_unique(rs)] == ["A", "B"]


def test_market_summary_numbers():
    rs = [
        card(1, "A", price=40, reviews=5000, bought=1000),  # 1500 units
        card(2, "B", price=60, reviews=50, bought=300),  # 350 units, newcomer
        card(3, "C", price=20, reviews=10, bought=None),  # 15 units
        card(4, "S", sponsored=True, bought=50),
    ]
    s = market_summary(rs)
    assert s["n"] == 3
    assert s["est_units_month"] == 1500 + 350 + 15
    assert s["est_revenue_month"] == 1500 * 40 + 350 * 60 + 15 * 20
    assert s["median_price"] == 40 and s["median_reviews"] == 50
    assert s["newcomers"] == 1 and s["with_badge"] == 2 and s["sponsored_cards"] == 1
    assert s["top3_share"] == 1.0
    assert 0 <= s["score"] <= 100
    assert set(s["scores"]) == {"demand", "competition", "newcomers", "price", "concentration"}


def test_market_summary_empty_and_missing_prices():
    assert market_summary([]) == {"n": 0}
    assert market_summary([card(1, "A", sponsored=True)]) == {"n": 0}
    s = market_summary([card(1, "A", price=None, reviews=None)])
    assert s["est_revenue_month"] == 0 and s["scores"]["price"] == 0


def test_price_fit():
    assert price_fit(50) == 100 and price_fit(30) == 100 and price_fit(120) == 100
    assert price_fit(15) == 0 and price_fit(204) == 0
    assert 0 < price_fit(22.5) < 100 and 0 < price_fit(160) < 100


def test_verdict_bands():
    assert verdict(70).startswith("值得") and verdict(50).startswith("一般") and verdict(10).startswith("谨慎")


def test_profit_gst_registered():
    r = profit(ProfitInput(price=55.0, landed_cost=12.0, fba_fee=7.5, referral_pct=15, storage_per_unit=0.3,
                           ads_pct=10, returns_pct=3, gst_registered=True))
    assert r["revenue"] == Decimal("50.00")
    assert r["gst_collected"] == Decimal("5.00")
    assert r["referral"] == Decimal("8.25")  # 15% of the GST-inclusive price
    assert r["ads"] == Decimal("5.00") and r["returns"] == Decimal("1.50")
    assert r["net"] == Decimal("50.00") - Decimal("8.25") - Decimal("7.50") - Decimal("0.30") - Decimal("5.00") \
        - Decimal("1.50") - Decimal("12.00")
    assert r["margin_pct"] == Decimal("30.9") and r["roi_pct"] == Decimal("128.8")
    assert r["breakeven_acos_pct"] == Decimal("40.9")


def test_profit_not_registered_pays_gst_on_fees():
    r = profit(ProfitInput(price=55.0, landed_cost=12.0, fba_fee=10.0, referral_pct=15, storage_per_unit=0,
                           ads_pct=0, returns_pct=0, gst_registered=False))
    assert r["revenue"] == Decimal("55.00") and r["gst_collected"] == Decimal("0.00")
    assert r["referral"] == Decimal("9.08")  # 8.25 * 1.1 = 9.075 -> half-up 9.08
    assert r["fba"] == Decimal("11.00")


def test_profit_rounding_and_loss():
    r = profit(ProfitInput(price=0.05, landed_cost=0, fba_fee=0, referral_pct=15, storage_per_unit=0,
                           ads_pct=0, returns_pct=0))
    assert r["revenue"] == Decimal("0.05")  # 0.0454.. -> 0.05
    loss = profit(ProfitInput(price=20, landed_cost=15, fba_fee=7.5))
    assert loss["net"] < 0 and loss["margin_pct"] < 0


@pytest.mark.parametrize("kw", [{"price": 0, "landed_cost": 1, "fba_fee": 1},
                                {"price": 10, "landed_cost": -1, "fba_fee": 1},
                                {"price": 10, "landed_cost": 1, "fba_fee": -1}])
def test_profit_rejects_bad_input(kw):
    with pytest.raises(ValueError):
        profit(ProfitInput(**kw))
