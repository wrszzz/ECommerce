"""Parse amazon.com.au search-result pages and product pages into plain dicts.

Selectors were checked against live amazon.com.au pages in Dec 2026. Amazon changes its markup
from time to time; every field is optional, so a change makes a field empty instead of crashing.
"""

from __future__ import annotations

import re

from bs4 import BeautifulSoup

ASIN_RE = re.compile(r"^[A-Z0-9]{10}$")
_BOUGHT_RE = re.compile(r"([\d.,]+)\s*([Kk])?\+?\s*bought in past month", re.I)
_RANK_RE = re.compile(r"#?\s*([\d,]+)\s+in\s+(.+?)(?:\s*\(See Top.*)?$", re.I)

CAPTCHA_MARKERS = (
    "/errors/validateCaptcha",
    "Enter the characters you see below",
    "Type the characters you see in this image",
    "api-services-support@amazon.com",
    "To discuss automated access to Amazon data",
)


def is_captcha(html: str) -> bool:
    """True when Amazon served a robot check instead of the real page."""
    return any(m in html for m in CAPTCHA_MARKERS)


def parse_price(text: str | None) -> float | None:
    """'$1,234.56' -> 1234.56. Ranges like '$10.00 - $20.00' return the lower price."""
    if not text:
        return None
    m = re.search(r"(\d[\d,]*(?:\.\d+)?)", text)
    if not m:
        return None
    try:
        return round(float(m.group(1).replace(",", "")), 2)
    except ValueError:
        return None


def parse_count(text: str | None) -> int | None:
    """'1,054 ratings' -> 1054, '(1.2K)' -> 1200, '(1,054)' -> 1054."""
    if not text:
        return None
    m = re.search(r"(\d[\d,]*(?:\.\d+)?)\s*([KkMm])?", text)
    if not m:
        return None
    num = float(m.group(1).replace(",", ""))
    mult = {"k": 1_000, "m": 1_000_000}.get((m.group(2) or "").lower(), 1)
    return int(round(num * mult))


def parse_rating(text: str | None) -> float | None:
    """'4.7 out of 5 stars' -> 4.7"""
    if not text:
        return None
    m = re.search(r"(\d(?:\.\d)?)\s*out of\s*5", text)
    return float(m.group(1)) if m else None


def parse_bought(text: str | None) -> int | None:
    """'300+ bought in past month' -> 300, '1K+ bought in past month' -> 1000."""
    if not text:
        return None
    m = _BOUGHT_RE.search(text)
    if not m:
        return None
    num = float(m.group(1).replace(",", ""))
    return int(round(num * (1000 if m.group(2) else 1)))


def parse_rank(text: str) -> tuple[int, str] | None:
    """'90 in Pet Supplies (See Top 100 in Pet Supplies)' -> (90, 'Pet Supplies')."""
    m = _RANK_RE.search(" ".join(text.split()))
    if not m:
        return None
    return int(m.group(1).replace(",", "")), m.group(2).strip()


def _text(el) -> str:
    return " ".join(el.get_text(" ", strip=True).split()) if el else ""


# --------------------------------------------------------------------------- search page
def parse_search(html: str) -> dict:
    """Return {'total_text': str, 'results': [ {position, asin, title, sponsored, price, ...} ]}.

    Sponsored and organic placements are both kept (Amazon often shows the same ASIN twice);
    `position` counts every card from 1 in page order.
    """
    soup = BeautifulSoup(html, "html.parser")
    info = soup.select_one('[data-component-type="s-result-info-bar"]')
    total_text = ""
    if info:
        m = re.search(r"[\d,\-\s]*of\s+(?:over\s+)?[\d,]+\s+results", _text(info))
        total_text = m.group(0).strip() if m else _text(info)[:80]

    results = []
    cards = soup.select('div[data-component-type="s-search-result"]')
    for pos, card in enumerate(cards, start=1):
        asin = (card.get("data-asin") or "").strip()
        if not ASIN_RE.match(asin):
            continue
        h2 = card.select_one("h2")
        aria = (h2.get("aria-label") or "") if h2 else ""
        title = _text(h2) or aria
        sponsored = aria.lower().startswith("sponsored") or bool(
            card.select_one(".puis-sponsored-label-text, .s-sponsored-label-text")
        )
        if title.lower().startswith("sponsored ad"):
            title = title.split("–", 1)[-1].strip()

        price_el = card.select_one("span.a-price:not(.a-text-price) span.a-offscreen")
        rrp_el = card.select_one("span.a-price.a-text-price span.a-offscreen")
        rating_el = card.select_one("span.a-icon-alt")
        reviews = None
        for a in card.select("[aria-label]"):
            label = a.get("aria-label") or ""
            if re.search(r"\d\s*(ratings?|reviews?)$", label, re.I):
                reviews = parse_count(label)
                break
        if reviews is None:  # fall back to the "(1K)" text next to the stars
            block = card.select_one('[data-cy="reviews-block"]')
            m = re.search(r"\(([\d.,]+[KkMm]?)\)", _text(block)) if block else None
            reviews = parse_count(m.group(1)) if m else None
        img = card.select_one("img.s-image")
        results.append(
            {
                "position": pos,
                "asin": asin,
                "title": title,
                "sponsored": sponsored,
                "price": parse_price(price_el.get_text() if price_el else None),
                "rrp": parse_price(rrp_el.get_text() if rrp_el else None),
                "rating": parse_rating(rating_el.get_text() if rating_el else None),
                "reviews": reviews,
                "bought_past_month": parse_bought(_text(card)),
                "image": img.get("src") if img else None,
            }
        )
    return {"total_text": total_text, "results": results}


# --------------------------------------------------------------------------- product page
def _detail_pairs(soup: BeautifulSoup) -> dict[str, str]:
    """Collect 'Product details' key/value rows from both layouts Amazon uses."""
    pairs: dict[str, str] = {}
    for th in soup.select("table.prodDetTable th, th.prodDetSectionEntry"):
        td = th.find_next_sibling("td")
        key = _text(th).strip(" :‎‏")
        if key and td is not None and key not in pairs:
            pairs[key] = td
    for li in soup.select("#detailBullets_feature_div li, #detailBulletsWrapper_feature_div li"):
        bold = li.select_one("span.a-text-bold")
        if not bold:
            continue
        key = _text(bold).replace("‎", "").replace("‏", "").strip(" :")
        val = li  # whole li; rank parser copes with the key prefix
        if key and key not in pairs:
            pairs[key] = val
    return pairs


def _ranks_from(el) -> list[tuple[int, str]]:
    """All '<rank> in <category>' pairs from a Best Sellers Rank cell / bullet, main rank first."""
    text = re.sub(r"\(\s*See Top[^)]*\)", " ", _text(el), flags=re.I)
    text = re.sub(r"^.*?Best Sellers Rank:?", "", text, flags=re.I)
    ranks: list[tuple[int, str]] = []
    for part in re.split(r"(?<![\d,#])(?=#?\d[\d,]*\s+in\s)", text):
        r = parse_rank(part.strip())
        if r and r not in ranks:
            ranks.append(r)
    return ranks


def parse_product(html: str, asin: str | None = None) -> dict:
    """Return a dict of product fields. Missing fields are None."""
    soup = BeautifulSoup(html, "html.parser")
    pairs = _detail_pairs(soup)

    found_asin = asin
    if "ASIN" in pairs:
        found_asin = _text(pairs["ASIN"]).split()[-1]
    if not found_asin:
        el = soup.select_one("#ASIN, input[name='ASIN']")
        found_asin = el.get("value") if el else None

    price = None
    for sel in (
        "#corePrice_feature_div span.a-price:not(.a-text-price) span.a-offscreen",
        "#corePriceDisplay_desktop_feature_div span.priceToPay span.a-offscreen",
        "#corePriceDisplay_desktop_feature_div span.a-price:not(.a-text-price) span.a-offscreen",
        "span.priceToPay span.a-offscreen",
        "#priceblock_ourprice",
    ):
        el = soup.select_one(sel)
        price = parse_price(el.get_text() if el else None)
        if price:
            break
    rrp_el = soup.select_one(
        "#corePriceDisplay_desktop_feature_div span.a-price.a-text-price span.a-offscreen, "
        "#corePrice_feature_div span.a-price.a-text-price span.a-offscreen"
    )

    rating_el = soup.select_one("#acrPopover")
    rating = parse_rating(rating_el.get("title") if rating_el else None)
    reviews_el = soup.select_one("#acrCustomerReviewText")

    ranks = _ranks_from(pairs["Best Sellers Rank"]) if "Best Sellers Rank" in pairs else []
    bought_el = soup.select_one("#social-proofing-faceout-title-tk_bought")

    merchant = _text(soup.select_one("#merchantInfoFeature_feature_div .offer-display-feature-text"))
    if not merchant:
        merchant = re.sub(r"^Sold by\s*", "", _text(soup.select_one("#merchantInfoFeature_feature_div")))
    ships = re.sub(
        r"^Ships from\s*", "", _text(soup.select_one("#fulfillerInfoFeature_feature_div"))
    )
    byline = _text(soup.select_one("#bylineInfo"))
    brand = _text(pairs["Brand Name"]) if "Brand Name" in pairs else (
        _text(pairs["Brand"]) if "Brand" in pairs else ""
    )
    if not brand and byline:
        brand = re.sub(r"^(Visit the|Brand:)\s*", "", byline).replace(" Store", "").strip()

    def detail(*keys: str) -> str | None:
        for k in keys:
            if k in pairs:
                txt = _text(pairs[k]).replace("\u200e", "").replace("\u200f", "")
                return re.sub(rf"^{re.escape(k)}\s*:?\s*", "", txt).strip() or None
        return None

    crumbs = [_text(a) for a in soup.select("#wayfinding-breadcrumbs_feature_div a")]
    return {
        "asin": found_asin,
        "title": _text(soup.select_one("#productTitle")) or None,
        "brand": brand or None,
        "price": price,
        "rrp": parse_price(rrp_el.get_text() if rrp_el else None),
        "rating": rating,
        "reviews": parse_count(reviews_el.get_text() if reviews_el else None),
        "bsr": ranks[0][0] if ranks else None,
        "bsr_category": ranks[0][1] if ranks else None,
        "sub_rank": ranks[1][0] if len(ranks) > 1 else None,
        "sub_category": ranks[1][1] if len(ranks) > 1 else None,
        "bought_past_month": parse_bought(_text(bought_el)) if bought_el else None,
        "seller": merchant or None,
        "ships_from": ships or None,
        "fba": ("amazon" in ships.lower()) if ships else None,
        "availability": _text(soup.select_one("#availability")) or None,
        "category_path": " > ".join(crumbs) or None,
        "date_first_available": detail("Date First Available"),
        "weight": detail("Item Weight", "Item weight", "Weight"),
        "dimensions": detail("Product Dimensions", "Package Dimensions", "Item Dimensions L x W x H"),
    }
