"""Keyword market summary + opportunity score, and an AU profit calculator."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from statistics import median

from .estimate import NO_BADGE_UNITS, badge_estimate, log_scale

TOP_N = 20
WEIGHTS = {"demand": 0.30, "competition": 0.25, "newcomers": 0.15, "price": 0.15, "concentration": 0.15}


def _linear(x: float, zero_at: float, full_at: float) -> float:
    """0 at zero_at, 100 at full_at (either direction), clamped."""
    if zero_at == full_at:
        return 100.0
    v = (x - zero_at) / (full_at - zero_at) * 100
    return max(0.0, min(100.0, v))


def price_fit(p: float, lo: float = 30, hi: float = 120) -> float:
    """100 inside the target band; falls to 0 at half the low end / 1.7x the high end."""
    if lo <= p <= hi:
        return 100.0
    if p < lo:
        return _linear(p, lo / 2, lo)
    return _linear(p, hi * 1.7, hi)


def organic_unique(results: list[dict]) -> list[dict]:
    """Organic cards in page order, one per ASIN (sponsored duplicates dropped)."""
    seen, out = set(), []
    for r in sorted(results, key=lambda r: r["position"]):
        if r.get("sponsored") or r["asin"] in seen:
            continue
        seen.add(r["asin"])
        out.append(r)
    return out


def market_summary(results: list[dict], top_n: int = TOP_N, price_band=(30, 120)) -> dict:
    """Summarise one search-results page. Empty input -> {'n': 0}."""
    organic = organic_unique(results)[:top_n]
    if not organic:
        return {"n": 0}
    rows = []
    for r in organic:
        units = badge_estimate(r.get("bought_past_month")) or NO_BADGE_UNITS
        price = r.get("price") or 0.0
        rows.append({**r, "est_units": units, "est_revenue": round(units * price, 2)})
    prices = [r["price"] for r in rows if r.get("price")]
    reviews = [r.get("reviews") or 0 for r in rows]
    total_rev = sum(r["est_revenue"] for r in rows)
    total_units = sum(r["est_units"] for r in rows)
    top3 = sum(sorted((r["est_revenue"] for r in rows), reverse=True)[:3])
    newcomers = [r for r in rows if (r.get("reviews") or 0) < 200 and (r.get("bought_past_month") or 0) >= 100]
    sponsored = sum(1 for r in results if r.get("sponsored"))
    amazon_brand = sum(1 for r in rows if "amazon basics" in (r.get("title") or "").lower()
                       or "amazonbasics" in (r.get("title") or "").lower())

    med_price = median(prices) if prices else 0.0
    med_reviews = median(reviews)
    top3_share = top3 / total_rev if total_rev else 0.0
    newcomer_share = len(newcomers) / len(rows)

    scores = {
        "demand": log_scale(total_rev, 5_000, 300_000),
        "competition": 100 - log_scale(max(med_reviews, 1), 50, 3_000),
        "newcomers": min(100.0, newcomer_share / 0.4 * 100),
        "price": price_fit(med_price, *price_band) if prices else 0.0,
        "concentration": _linear(top3_share, 0.85, 0.40),
    }
    overall = sum(scores[k] * w for k, w in WEIGHTS.items())
    return {
        "n": len(rows),
        "rows": rows,
        "median_price": round(med_price, 2),
        "median_reviews": med_reviews,
        "est_units_month": total_units,
        "est_revenue_month": round(total_rev, 2),
        "top3_share": round(top3_share, 3),
        "newcomers": len(newcomers),
        "with_badge": sum(1 for r in rows if r.get("bought_past_month")),
        "sponsored_cards": sponsored,
        "amazon_brand": amazon_brand,
        "scores": {k: round(v, 1) for k, v in scores.items()},
        "score": round(overall, 1),
    }


def verdict(score: float) -> str:
    if score >= 65:
        return "值得深入：需求和竞争比较平衡，可以找工厂报价、算利润。"
    if score >= 45:
        return "一般：有机会但要差异化（套装、尺寸、材质），先看看差评里的痛点。"
    return "谨慎：需求太小，或头部卖家太强/评论门槛太高。"


# --------------------------------------------------------------------------- profit
def money(x) -> Decimal:
    return Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@dataclass
class ProfitInput:
    price: float  # selling price shown on Amazon, GST-inclusive
    landed_cost: float  # per unit: product + freight + duty to the FBA warehouse, ex GST
    fba_fee: float  # per unit fulfilment fee, ex GST (from Seller Central's revenue calculator)
    referral_pct: float = 15.0  # most AU categories are 15%; check yours
    storage_per_unit: float = 0.30  # monthly storage allocated per unit sold
    ads_pct: float = 10.0  # ad spend as % of sales (TACoS)
    returns_pct: float = 3.0  # % of sales lost to returns/refunds
    gst_registered: bool = True


def profit(inp: ProfitInput) -> dict:
    """Per-unit profit for amazon.com.au. Amounts in A$, rounded half-up to cents.

    GST registered: sales are counted ex GST (price / 11 * 10) and the GST on Amazon's fees is
    claimed back. Not registered: you keep the full price, but Amazon's fees cost you +10% GST.
    """
    price = money(inp.price)
    if price <= 0:
        raise ValueError("售价必须大于 0")
    if inp.landed_cost < 0 or inp.fba_fee < 0:
        raise ValueError("成本和费用不能是负数")
    gst_on_fees = Decimal("1") if inp.gst_registered else Decimal("1.1")
    revenue = money(price * 10 / 11) if inp.gst_registered else price
    gst_collected = price - revenue
    referral = money(price * Decimal(str(inp.referral_pct)) / 100 * gst_on_fees)
    fba = money(Decimal(str(inp.fba_fee)) * gst_on_fees)
    storage = money(Decimal(str(inp.storage_per_unit)) * gst_on_fees)
    ads = money(revenue * Decimal(str(inp.ads_pct)) / 100)
    returns = money(revenue * Decimal(str(inp.returns_pct)) / 100)
    landed = money(inp.landed_cost)
    costs = referral + fba + storage + ads + returns + landed
    net = revenue - costs
    margin = (net / revenue * 100) if revenue else Decimal("0")
    roi = (net / landed * 100) if landed else Decimal("0")
    before_ads = net + ads
    breakeven_acos = (before_ads / revenue * 100) if revenue else Decimal("0")
    q = Decimal("0.1")
    return {
        "revenue": revenue,
        "gst_collected": gst_collected,
        "referral": referral,
        "fba": fba,
        "storage": storage,
        "ads": ads,
        "returns": returns,
        "landed": landed,
        "net": net,
        "margin_pct": margin.quantize(q, rounding=ROUND_HALF_UP),
        "roi_pct": roi.quantize(q, rounding=ROUND_HALF_UP),
        "breakeven_acos_pct": breakeven_acos.quantize(q, rounding=ROUND_HALF_UP),
    }
