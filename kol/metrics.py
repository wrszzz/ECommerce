"""Pure functions: engagement, contact extraction, Australia signals, scoring.

Everything here is deterministic and unit-tested (tests/test_metrics.py).
"""

from __future__ import annotations

import re
from collections.abc import Iterable

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
MENTION_RE = re.compile(r"(?<![A-Za-z0-9._])@([A-Za-z0-9._]{2,30})")
HASHTAG_RE = re.compile(r"#(\w+)", re.UNICODE)

AU_STRONG = [
    "australia", "aussie", "🇦🇺", "sydney", "melbourne", "brisbane", "perth",
    "adelaide", "gold coast", "canberra", "hobart", "darwin", "sunshine coast",
    "newcastle nsw", "geelong", "tasmania", "queensland", "victoria, au",
    "new south wales", ".com.au",
]
# Short state codes only count as whole words, to avoid matching "wa" in "water".
AU_STATE_CODES = ["nsw", "vic", "qld", "tas", "act", "nt"]

TIERS = [
    (1_000, "nano"),       # 1k-10k
    (10_000, "micro"),     # 10k-100k
    (100_000, "mid"),      # 100k-500k
    (500_000, "macro"),    # 500k-1M
    (1_000_000, "mega"),   # 1M+
]


def extract_emails(*texts: str | None) -> list[str]:
    """Return unique emails (lower-case, in order of appearance)."""
    seen: list[str] = []
    for text in texts:
        for match in EMAIL_RE.findall(text or ""):
            email = match.lower().rstrip(".")
            if email not in seen:
                seen.append(email)
    return seen


def extract_mentions(texts: Iterable[str | None], exclude: Iterable[str] = ()) -> list[str]:
    """Return unique @handles mentioned in captions (lower-case)."""
    skip = {e.lower().lstrip("@") for e in exclude}
    found: list[str] = []
    for text in texts:
        for handle in MENTION_RE.findall(text or ""):
            h = handle.lower().rstrip(".")
            if h and h not in skip and h not in found:
                found.append(h)
    return found


def engagement_rate(posts: list[dict], followers: int | None) -> float | None:
    """Average (likes + comments) per post divided by followers, as a percentage.

    Posts with hidden like counts are skipped. Returns None when it cannot be
    computed (no followers, or no usable posts). Rounded to 2 decimals.
    """
    if not followers or followers <= 0:
        return None
    totals = []
    for p in posts:
        likes = p.get("like_count")
        if likes is None:
            continue
        totals.append(int(likes) + int(p.get("comments_count") or 0))
    if not totals:
        return None
    return round(sum(totals) / len(totals) / followers * 100, 2)


def tier(followers: int | None) -> str:
    if not followers or followers < TIERS[0][0]:
        return "under-1k"
    name = TIERS[0][1]
    for threshold, label in TIERS:
        if followers >= threshold:
            name = label
    return name


def au_signals(*texts: str | None) -> list[str]:
    """Return the Australia-related words found in bio / website / captions."""
    blob = " ".join(t for t in texts if t).lower()
    hits = [w for w in AU_STRONG if w in blob]
    for code in AU_STATE_CODES:
        if re.search(rf"(?<![a-z]){code}(?![a-z])", blob):
            hits.append(code.upper())
    return hits


def engagement_score(rate: float | None) -> float:
    """Map engagement % to 0-100. 1% = 30, 3% = 70, 6%+ = 100 (piecewise linear)."""
    if rate is None:
        return 0.0
    if rate <= 0:
        return 0.0
    if rate < 1:
        return round(rate * 30, 1)
    if rate < 3:
        return round(30 + (rate - 1) * 20, 1)
    if rate < 6:
        return round(70 + (rate - 3) * 10, 1)
    return 100.0


TIER_SCORE = {"under-1k": 20, "nano": 85, "micro": 100, "mid": 70, "macro": 40, "mega": 20}


def overall_score(fit: float | None, rate: float | None, followers: int | None,
                  au_likely: bool) -> float:
    """Weighted 0-100 score: product fit 45%, engagement 25%, size 15%, Australia 15%.

    Size favours nano/micro creators (cheaper, better engagement, more likely
    to accept free product / commission deals).
    """
    fit_part = max(0.0, min(100.0, fit or 0.0)) * 0.45
    eng_part = engagement_score(rate) * 0.25
    size_part = TIER_SCORE[tier(followers)] * 0.15
    au_part = (100 if au_likely else 0) * 0.15
    return round(fit_part + eng_part + size_part + au_part, 1)


def clean_username(raw: str) -> str:
    """Accept '@name', 'name', or an instagram.com URL; return 'name' or ''."""
    s = (raw or "").strip()
    m = re.search(r"instagram\.com/([A-Za-z0-9._]+)", s)
    if m:
        s = m.group(1)
    s = s.lstrip("@").strip().strip("/").lower()
    return s if re.fullmatch(r"[a-z0-9._]{1,30}", s) else ""
