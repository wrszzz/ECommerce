import pytest

from radar.estimate import SalesModel, badge_bucket, badge_estimate, log_scale


@pytest.mark.parametrize(
    "badge,bucket,est",
    [(50, (50, 100), 75), (100, (100, 200), 150), (300, (300, 400), 350), (900, (900, 1000), 950),
     (1000, (1000, 2000), 1500), (10000, (10000, 15000), 12500), (None, None, None), (0, None, None)],
)
def test_badge(badge, bucket, est):
    assert badge_bucket(badge) == bucket
    assert badge_estimate(badge) == est


def test_default_curve_monotonic_and_anchor():
    m = SalesModel()
    u90 = m.units_from_bsr(90, "Pet Supplies")
    assert 300 <= u90 <= 500  # anchored on the observed '300+ at BSR 90'
    assert m.units_from_bsr(10, "Pet Supplies") > u90 > m.units_from_bsr(5000, "Pet Supplies")
    assert m.units_from_bsr(None, "Pet Supplies") is None and m.units_from_bsr(0, "x") is None
    assert m.units_from_bsr(100, "Home") > m.units_from_bsr(100, "Pet Supplies")  # bigger category
    assert m.units_from_bsr(100, "Unknown Cat") == m.units_from_bsr(100, "Pet Supplies")


def test_monthly_units_prefers_badge_range():
    m = SalesModel()
    units, how = m.monthly_units(bsr=90, category="Pet Supplies", badge=300)
    assert how == "badge+bsr" and 300 <= units < 400
    units, how = m.monthly_units(bsr=5000, category="Pet Supplies", badge=1000)  # curve disagrees
    assert (units, how) == (1500, "badge")
    assert m.monthly_units(bsr=None, category=None, badge=None) == (None, "")
    assert m.monthly_units(bsr=200, category="Pet Supplies")[1] == "bsr"


def test_calibration():
    # store sells 2x the default curve in Toys
    base = SalesModel()
    pts = []
    for bsr in (50, 200, 800):
        units = base.units_from_bsr(bsr, "Toys & Games") * 2
        badge = 100 * (units // 100) if units >= 100 else 50
        pts.append({"bsr": bsr, "bsr_category": "Toys & Games", "bought_past_month": badge})
    m = SalesModel(pts)
    assert m.n_points == 3 and "toys & games" in m.cat_a
    assert m.units_from_bsr(200, "Toys & Games") > base.units_from_bsr(200, "Toys & Games") * 1.5
    assert m.global_factor > 1.5  # other categories nudged the same way
    assert "校准" in m.describe()


def test_too_few_points_keeps_defaults():
    m = SalesModel([{"bsr": 10, "bsr_category": "Home", "bought_past_month": 50},
                    {"bsr": None, "bsr_category": "Home", "bought_past_month": 50}])
    assert m.n_points == 1 and m.global_factor == 1.0 and not m.cat_a
    assert "尚未校准" in m.describe()


def test_log_scale():
    assert log_scale(1, 10, 1000) == 0 and log_scale(5000, 10, 1000) == 100
    assert log_scale(100, 10, 1000) == pytest.approx(50)
