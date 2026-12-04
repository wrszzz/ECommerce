"""Claude-powered helpers. Every function has a no-API-key fallback so the
app still works (with simpler output) before an Anthropic key is added."""

from __future__ import annotations

import json
import re

from .config import Settings

FALLBACK_BETA = "server-side-fallback-2026-07-01"


class AIError(RuntimeError):
    pass


def _call_json(settings: Settings, prompt: str, schema: dict, effort: str = "low") -> dict:
    import anthropic  # imported lazily so tests don't need a key

    client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
    try:
        resp = client.beta.messages.create(
            model=settings.claude_model,
            max_tokens=16000,
            betas=[FALLBACK_BETA],
            fallbacks="default",
            output_config={
                "effort": effort,
                "format": {"type": "json_schema", "schema": schema},
            },
            messages=[{"role": "user", "content": prompt}],
        )
    except anthropic.AuthenticationError as e:
        raise AIError("Anthropic API key 无效，请检查 .env 里的 ANTHROPIC_API_KEY") from e
    except anthropic.RateLimitError as e:
        raise AIError("Claude 调用太频繁，请稍等一分钟再试") from e
    except anthropic.APIStatusError as e:
        raise AIError(f"Claude 接口出错：{e.status_code} {e.message}") from e
    except anthropic.APIConnectionError as e:
        raise AIError("连不上 Claude 接口，请检查网络") from e
    if resp.stop_reason == "refusal":
        raise AIError("Claude 拒绝了这次请求，请改写商品描述后重试")
    text = next((b.text for b in resp.content if b.type == "text"), "")
    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        raise AIError("Claude 返回的内容无法解析，请重试") from e


# ---------------------------------------------------------------- keywords

KEYWORD_SCHEMA = {
    "type": "object",
    "properties": {
        "hashtags": {"type": "array", "items": {"type": "string"}},
        "creator_types": {"type": "array", "items": {"type": "string"}},
        "selling_points": {"type": "array", "items": {"type": "string"}},
        "avoid": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["hashtags", "creator_types", "selling_points", "avoid"],
    "additionalProperties": False,
}


def suggest_keywords(settings: Settings, product: str, market: str = "Australia") -> dict:
    """Turn a product description into Instagram hashtags + ideal creator profile."""
    if not settings.has_ai:
        words = re.findall(r"[A-Za-z]{4,}", product.lower())
        tags = list(dict.fromkeys(words))[:6]
        return {
            "hashtags": [*tags, "australia", "aussiemade"][:8],
            "creator_types": ["（未配置 Claude，无法自动分析）"],
            "selling_points": [],
            "avoid": [],
        }
    prompt = f"""You help a small Amazon {market} seller find Instagram influencers.

Product (may be in Chinese):
{product}

Return:
- hashtags: 10-15 Instagram hashtags (no '#', lowercase, no spaces) that creators in {market}
  who would genuinely use this product post under. Mix: niche + {market}-local
  (e.g. dogsofmelbourne) + use-case tags. Avoid huge generic tags like 'love' or 'instagood'.
- creator_types: 4-6 short English descriptions of ideal creators (e.g. "dog mum with road-trip content").
- selling_points: 3-5 short English selling points to mention in outreach.
- avoid: 2-4 kinds of accounts that look relevant but are a bad fit (e.g. competitor brands, meme pages)."""
    out = _call_json(settings, prompt, KEYWORD_SCHEMA)
    out["hashtags"] = [h.lstrip("#").replace(" ", "").lower() for h in out["hashtags"] if h.strip()]
    return out


# ---------------------------------------------------------------- analysis

ANALYSIS_SCHEMA = {
    "type": "object",
    "properties": {
        "niche": {"type": "string"},
        "summary_zh": {"type": "string"},
        "fit_score": {"type": "integer"},
        "fit_reason_zh": {"type": "string"},
        "located_in_australia": {"type": "string", "enum": ["yes", "likely", "unknown", "no"]},
        "is_brand_or_shop": {"type": "boolean"},
        "red_flags_zh": {"type": "array", "items": {"type": "string"}},
    },
    "required": [
        "niche", "summary_zh", "fit_score", "fit_reason_zh",
        "located_in_australia", "is_brand_or_shop", "red_flags_zh",
    ],
    "additionalProperties": False,
}


def analyse_profile(settings: Settings, product: str, profile: dict) -> dict:
    """Ask Claude how well an influencer fits the product. fit_score is 0-100."""
    if not settings.has_ai:
        return {
            "niche": "",
            "summary_zh": "（未配置 Claude，未做 AI 分析）",
            "fit_score": 50,
            "fit_reason_zh": "",
            "located_in_australia": "unknown",
            "is_brand_or_shop": False,
            "red_flags_zh": [],
        }
    captions = "\n---\n".join((m.get("caption") or "")[:400] for m in profile.get("media", [])[:10])
    prompt = f"""Evaluate this Instagram account as a paid/gifted promoter for the product below.

PRODUCT:
{product}

ACCOUNT @{profile.get('username')}
Name: {profile.get('name')}
Followers: {profile.get('followers_count')}
Bio: {profile.get('biography')}
Website: {profile.get('website')}
Recent captions:
{captions}

Return JSON:
- niche: 2-5 English words.
- summary_zh: 2 sentences in Simplified Chinese describing who they are and their audience.
- fit_score: 0-100, how likely their audience buys this product from them.
- fit_reason_zh: one sentence in Simplified Chinese.
- located_in_australia: yes / likely / unknown / no, from bio, captions, places.
- is_brand_or_shop: true if it is a company/shop rather than a person or pet creator.
- red_flags_zh: Chinese short notes, e.g. 疑似买粉, 已推竞品, 内容不适合, 很久没更新. Empty if none."""
    out = _call_json(settings, prompt, ANALYSIS_SCHEMA)
    out["fit_score"] = max(0, min(100, int(out["fit_score"])))
    return out


# ---------------------------------------------------------------- outreach

DRAFT_SCHEMA = {
    "type": "object",
    "properties": {
        "subject": {"type": "string"},
        "body": {"type": "string"},
        "dm": {"type": "string"},
    },
    "required": ["subject", "body", "dm"],
    "additionalProperties": False,
}

OFFER_TEXT = {
    "gift": "a free product to try, no obligation to post",
    "gift_post": "a free product in exchange for one honest post/reel",
    "paid": "a paid collaboration (ask for their rate card)",
    "affiliate": "free product plus commission on sales via an Amazon affiliate / discount code",
}


def draft_outreach(settings: Settings, product: str, brand: str, inf: dict,
                   offer: str, sender: str, follow_up: bool = False) -> dict:
    """Personalised first-contact (or follow-up) email + shorter Instagram DM, in English."""
    name = inf.get("name") or inf.get("username")
    offer_text = OFFER_TEXT.get(offer, offer)
    if not settings.has_ai:
        if follow_up:
            body = (f"Hi {name},\n\nJust following up on my note last week about {brand}. "
                    f"Happy to send you one to try - would you be interested?\n\nCheers,\n{sender}")
        else:
            # Skip the product text if it isn't English (e.g. written in Chinese).
            about = f":\n{product}" if product.isascii() and product.strip() else "."
            body = (f"Hi {name},\n\nI've been enjoying your content on Instagram. I run {brand}, "
                    f"a small Australian business, and I think our product would suit your audience"
                    f"{about}\n\nWe'd love to offer you {offer_text}. "
                    f"If you're interested, just reply with your postal address.\n\nCheers,\n{sender}")
        return {
            "subject": f"Collab idea for @{inf.get('username')} - {brand}",
            "body": body,
            "dm": body.split("\n\n", 1)[-1][:900],
        }
    kind = "a polite follow-up (they haven't replied to the first message 5+ days ago)" if follow_up \
        else "a first-contact message"
    prompt = f"""Write {kind} from a small Australian Amazon seller to an Instagram creator.

Brand: {brand}
Sender: {sender}
Product: {product}
Offer: {offer_text}
Creator: @{inf.get('username')} ({name}), {inf.get('followers_count')} followers
About them: {inf.get('summary_zh') or inf.get('biography')}
Niche: {inf.get('niche')}

Rules: Australian English, warm and genuine, mention one specific thing about their content
(based on the info above, don't invent specifics you don't know), clear offer, easy yes
(reply with address / rate). Email body under 130 words, no hype, no emojis overload,
no fake claims. Include "Reply STOP if you'd rather not hear from us" in the email.
DM under 450 characters. Return subject, body (email), dm."""
    return _call_json(settings, prompt, DRAFT_SCHEMA, effort="medium")
