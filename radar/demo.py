"""Fictional data for demo mode (no network). All ASINs start with 'DEMO'."""

from __future__ import annotations

import random
import zlib
from datetime import UTC, datetime, timedelta

from . import db

# keyword -> (price range A$, demand level, review scale, title words)
PROFILES = {
    "dog car seat cover": ((25, 90), 1.0, 900, ["Waterproof Dog Car Seat Cover", "Pet Hammock", "Back Seat"]),
    "dog car seat": ((35, 120), 0.6, 400, ["Dog Booster Seat", "Elevated Pet Car Seat", "Small Dogs"]),
    "weighted vest": ((40, 160), 0.8, 700, ["Adjustable Weighted Vest", "Running Training Vest", "10kg"]),
    "couples gift box": ((25, 70), 0.15, 120, ["Couples Gift Set", "Anniversary Gift Box", "For Him Her"]),
}
DEFAULT_PROFILE = ((20, 80), 0.5, 500, ["Product", "Premium", "Pack"])
BRANDS = ["Pawzy", "Kurrajong", "Wombat & Co", "TrailMate", "Iron Koala", "Lumi", "Bondi Pets", "Ozfit",
          "Gumleaf", "Harbour Home", "Coral", "Bilby"]
BADGES = [1000, 900, 800, 700, 600, 500, 400, 300, 200, 100, 50]


def _rng(*parts) -> random.Random:
    return random.Random(zlib.crc32("|".join(map(str, parts)).encode()))


def demo_asin(keyword: str, i: int) -> str:
    return f"DEMO{zlib.crc32(f'{keyword}{i}'.encode()) % 1_000_000:06d}"


def search(keyword: str) -> dict:
    """A fake search-results page in the same shape as parse.parse_search()."""
    kw = keyword.strip().lower()
    (lo, hi), demand, rev_scale, words = PROFILES.get(kw, DEFAULT_PROFILE)
    rng = _rng(kw, datetime.now(UTC).date())
    results = []
    pos = 0
    for i in range(40):
        rank_factor = 1 / (1 + i * 0.35)
        units = demand * 1200 * rank_factor * rng.uniform(0.4, 1.6)
        badge = next((b for b in BADGES if units >= b), None)
        reviews = int(rev_scale * rng.lognormvariate(0, 1.1) * (1.4 if i < 5 else 1))
        if rng.random() < 0.15:  # a few young listings selling well
            reviews = rng.randint(3, 150)
        brand = BRANDS[(zlib.crc32(f"{kw}{i}".encode())) % len(BRANDS)]
        title = f"{brand} {words[0]} - {words[1]}, {words[2]} (Demo)"
        price = round(rng.uniform(lo, hi), 2) - 0.01
        card = {
            "asin": demo_asin(kw, i),
            "title": title,
            "price": round(price, 2),
            "rrp": round(price * 1.3, 2) if rng.random() < 0.3 else None,
            "rating": round(rng.uniform(3.8, 4.8), 1),
            "reviews": max(0, reviews),
            "bought_past_month": badge,
            "image": None,
        }
        if i % 7 == 0:  # sponsored placement before some organic cards
            pos += 1
            results.append({**card, "position": pos, "sponsored": True})
        pos += 1
        results.append({**card, "position": pos, "sponsored": False})
    return {"total_text": f"1-48 of over {int(demand * 9000):,} results (demo)", "results": results}


def product(asin: str, card: dict | None = None) -> dict:
    """A fake product page for one demo ASIN."""
    rng = _rng(asin)
    card = card or {}
    badge = card.get("bought_past_month")
    units = (badge or 20) * rng.uniform(1.0, 1.3)
    bsr = max(1, int((18_000 / units) ** (1 / 0.85)))
    return {
        "asin": asin,
        "title": card.get("title") or f"Demo product {asin}",
        "brand": (card.get("title") or "Demo").split()[0],
        "price": card.get("price") or round(rng.uniform(20, 90), 2),
        "rrp": card.get("rrp"),
        "rating": card.get("rating") or 4.3,
        "reviews": card.get("reviews") or rng.randint(5, 2000),
        "bsr": bsr,
        "bsr_category": "Pet Supplies",
        "sub_rank": max(1, bsr // 40),
        "sub_category": "Dog Car Seat Covers",
        "bought_past_month": badge,
        "seller": "Demo Seller AU",
        "ships_from": "Amazon",
        "fba": True,
        "availability": "In stock",
        "category_path": "Pet Supplies > Dogs > Carriers & Travel Products (Demo)",
        "date_first_available": f"{rng.randint(1, 28)} March {rng.randint(2019, 2026)}",
        "weight": f"{rng.uniform(0.6, 2.5):.2f} kg",
        "dimensions": "40 x 30 x 10 cm",
    }


def seed(conn, days: int = 45) -> int:
    """Create a tracked demo watch-list with `days` of daily history. Returns products added."""
    page = search("dog car seat cover")
    cards = [r for r in page["results"] if not r["sponsored"]][:6]
    start = datetime.now(UTC) - timedelta(days=days)
    for card in cards:
        p = product(card["asin"], card)
        db.upsert_product(conn, p["asin"], p, demo=True)
        db.set_tracked(conn, p["asin"], True, "狗狗汽车座垫（演示）")
        rng = _rng(p["asin"], "hist")
        reviews = max(0, int(p["reviews"] * 0.85))
        price = p["price"]
        for d in range(days + 1):
            ts = (start + timedelta(days=d)).strftime("%Y-%m-%d 09:00:00")
            reviews += rng.choice([0, 0, 1, 1, 2, 3])
            if rng.random() < 0.08:
                price = round(p["price"] * rng.choice([0.85, 0.9, 1.0, 1.0]), 2)
            bsr = max(1, int(p["bsr"] * rng.uniform(0.6, 1.5)))
            db.add_snapshot(conn, p["asin"], {**p, "price": price, "reviews": reviews, "bsr": bsr}, "demo", ts)
    return len(cards)
