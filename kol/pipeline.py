"""Glue: turn a raw Instagram profile into a scored influencer record."""

from __future__ import annotations

import csv
import io

from . import ai, metrics
from .config import Settings


def build_record(settings: Settings, product: str, profile: dict, source: str) -> dict:
    media = profile.get("media", [])
    followers = profile.get("followers_count")
    captions = [m.get("caption") for m in media]
    rate = metrics.engagement_rate(media, followers)
    signals = metrics.au_signals(profile.get("biography"), profile.get("website"), *captions)
    analysis = ai.analyse_profile(settings, product, profile)
    if analysis["located_in_australia"] == "unknown" and signals:
        analysis["located_in_australia"] = "likely"
    au_likely = analysis["located_in_australia"] in ("yes", "likely")
    fit = analysis["fit_score"]
    if analysis["is_brand_or_shop"]:
        fit = min(fit, 20)  # shops rarely promote other sellers' products
    return {
        "name": profile.get("name"),
        "biography": profile.get("biography"),
        "website": profile.get("website"),
        "followers": followers,
        "following": profile.get("follows_count"),
        "media_count": profile.get("media_count"),
        "engagement": rate,
        "tier": metrics.tier(followers),
        "emails": metrics.extract_emails(profile.get("biography"), profile.get("website")),
        "au_signals": signals,
        "niche": analysis["niche"],
        "summary_zh": analysis["summary_zh"],
        "fit_score": fit,
        "fit_reason_zh": analysis["fit_reason_zh"],
        "located_au": analysis["located_in_australia"],
        "is_brand": analysis["is_brand_or_shop"],
        "red_flags": analysis["red_flags_zh"],
        "score": metrics.overall_score(fit, rate, followers, au_likely),
        "source": source,
    }


def usernames_from_csv(data: bytes) -> list[str]:
    """Read usernames from a CSV exported by any influencer tool (or typed by hand).

    Looks for a column named like username / handle / instagram / account / url;
    otherwise uses the first column. Header row optional.
    """
    text = data.decode("utf-8-sig", errors="replace")
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        return []
    header = [h.strip().lower() for h in rows[0]]
    col, start = 0, 0
    for i, h in enumerate(header):
        if any(k in h for k in ("username", "handle", "instagram", "account", "url", "用户名")):
            col, start = i, 1
            break
    else:
        if not metrics.clean_username(rows[0][0] if rows[0] else ""):
            start = 1
    out: list[str] = []
    for row in rows[start:]:
        if len(row) > col:
            u = metrics.clean_username(row[col])
            if u and u not in out:
                out.append(u)
    return out
