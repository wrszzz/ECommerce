"""Monthly-sales estimates for amazon.com.au.

Two signals:
1. Amazon's own "X+ bought in past month" badge (a real lower bound, shown on search and
   product pages). Used directly when present.
2. Best Sellers Rank (BSR) -> units with a power curve  units = A * BSR^-B  per top category.

The default curve constants below are ROUGH starting points for the AU store (much smaller than
the US store). They were anchored on one observed point (Pet Supplies, BSR 90 showed "300+ bought
in past month", Dec 2026) plus relative category sizes. The app re-fits A automatically from
your own collected (BSR, badge) pairs, so estimates improve the more product pages you read.
"""

from __future__ import annotations

import math
from statistics import median

DEFAULT_B = 0.85
_PET_A = 18_000.0
# Relative size of top-level AU categories vs Pet Supplies (guesses, refined by calibration).
CATEGORY_SCALE = {
    "pet supplies": 1.0,
    "home": 1.6,
    "kitchen & dining": 1.4,
    "home improvement": 1.0,
    "garden": 0.8,
    "sports, fitness & outdoors": 1.0,
    "sports & outdoors": 1.0,
    "health, household & personal care": 1.5,
    "health & household": 1.5,
    "beauty": 1.3,
    "toys & games": 1.2,
    "baby": 0.9,
    "automotive": 0.7,
    "electronics": 0.9,
    "computers": 0.8,
    "clothing, shoes & accessories": 1.1,
    "fashion": 1.1,
    "office products": 0.7,
}
NO_BADGE_UNITS = 15  # a search card without a badge sold < 50 last month; assume ~15
MIN_CAL_POINTS = 3


def badge_bucket(badge: int | None) -> tuple[int, int] | None:
    """'300+' -> (300, 400): the range of real monthly sales the badge stands for."""
    if badge is None or badge <= 0:
        return None
    if badge < 100:
        nxt = 100
    elif badge < 1000:
        nxt = badge + 100
    elif badge < 10_000:
        nxt = badge + 1000
    else:
        nxt = int(badge * 1.5)
    return badge, nxt


def badge_estimate(badge: int | None) -> int | None:
    """'300+' -> 350: the badge is a lower bound, take the middle of its bucket."""
    b = badge_bucket(badge)
    return int(round((b[0] + b[1]) / 2)) if b else None


def _norm(cat: str | None) -> str:
    return (cat or "").strip().lower()


class SalesModel:
    def __init__(self, points: list[dict] | None = None, b: float = DEFAULT_B):
        """points: [{'bsr': int, 'bsr_category': str, 'bought_past_month': int}, ...]"""
        self.b = b
        self.global_factor = 1.0
        self.cat_a: dict[str, float] = {}
        self.n_points = 0
        if points:
            self.fit(points)

    def default_a(self, cat: str | None) -> float:
        return _PET_A * CATEGORY_SCALE.get(_norm(cat), 1.0)

    def fit(self, points: list[dict]) -> None:
        good = [
            p for p in points
            if p.get("bsr") and p["bsr"] > 0 and badge_estimate(p.get("bought_past_month"))
        ]
        self.n_points = len(good)
        ratios = []
        by_cat: dict[str, list[float]] = {}
        for p in good:
            units = badge_estimate(p["bought_past_month"])
            a = units * p["bsr"] ** self.b
            ratios.append(a / self.default_a(p.get("bsr_category")))
            by_cat.setdefault(_norm(p.get("bsr_category")), []).append(a)
        if len(ratios) >= MIN_CAL_POINTS:
            self.global_factor = median(ratios)
        self.cat_a = {c: median(v) for c, v in by_cat.items() if len(v) >= MIN_CAL_POINTS}

    def a_for(self, cat: str | None) -> float:
        return self.cat_a.get(_norm(cat)) or self.default_a(cat) * self.global_factor

    def units_from_bsr(self, bsr: int | None, cat: str | None) -> int | None:
        if not bsr or bsr <= 0:
            return None
        return max(0, int(round(self.a_for(cat) * bsr ** -self.b)))

    def monthly_units(self, *, bsr=None, category=None, badge=None) -> tuple[int | None, str]:
        """Best estimate and where it came from: 'badge', 'bsr' or ''."""
        bucket = badge_bucket(badge)
        from_bsr = self.units_from_bsr(bsr, category)
        if bucket is not None:
            # the badge gives the range; the BSR curve may place the product inside it
            if from_bsr is not None and bucket[0] <= from_bsr < bucket[1]:
                return from_bsr, "badge+bsr"
            return badge_estimate(badge), "badge"
        if from_bsr is not None:
            return from_bsr, "bsr"
        return None, ""

    def describe(self) -> str:
        if self.cat_a:
            cats = "、".join(sorted(self.cat_a))
            return f"已用你收集的 {self.n_points} 个数据点校准（按类目校准：{cats}）。"
        if self.n_points >= MIN_CAL_POINTS:
            return f"已用你收集的 {self.n_points} 个数据点整体校准（系数 {self.global_factor:.2f}）。"
        return (
            f"尚未校准（有效数据点 {self.n_points} 个，需要至少 {MIN_CAL_POINTS} 个）。"
            "现在是粗略默认值，读取更多商品详情页后会自动校准。"
        )


def log_scale(x: float, lo: float, hi: float) -> float:
    """Map x to 0..100 on a log scale between lo (0) and hi (100)."""
    if x <= lo:
        return 0.0
    if x >= hi:
        return 100.0
    return 100.0 * (math.log(x) - math.log(lo)) / (math.log(hi) - math.log(lo))
