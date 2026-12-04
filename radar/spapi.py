"""Amazon Selling Partner API (official) - optional, needs a seller account + developer app.

Gives BSR (sales ranks), title/brand and current offers for any ASIN on amazon.com.au, without
reading web pages. No review counts or "bought in past month" (those only exist on the pages).
Since 2023 SP-API needs only an LWA access token (no AWS signing).
"""

from __future__ import annotations

import time

import requests

from .config import SPAPI_ENDPOINT_FE, SPAPI_MARKETPLACE_ID_AU, Settings

LWA_URL = "https://api.amazon.com/auth/o2/token"


class SpApiError(Exception):
    pass


class SpApiClient:
    def __init__(self, settings: Settings, session: requests.Session | None = None):
        if not settings.has_spapi:
            raise SpApiError("还没配置 SP-API（SPAPI_CLIENT_ID / SPAPI_CLIENT_SECRET / SPAPI_REFRESH_TOKEN）")
        self.s = settings
        self.http = session or requests.Session()
        self._token = ""
        self._token_exp = 0.0

    def _access_token(self) -> str:
        if self._token and time.time() < self._token_exp - 60:
            return self._token
        r = self.http.post(
            LWA_URL,
            data={
                "grant_type": "refresh_token",
                "refresh_token": self.s.spapi_refresh_token,
                "client_id": self.s.spapi_client_id,
                "client_secret": self.s.spapi_client_secret,
            },
            timeout=30,
        )
        if r.status_code != 200:
            raise SpApiError(f"SP-API 登录失败（HTTP {r.status_code}）：{r.text[:200]}")
        data = r.json()
        self._token = data["access_token"]
        self._token_exp = time.time() + int(data.get("expires_in", 3600))
        return self._token

    def _get(self, path: str, params: dict) -> dict:
        for attempt in range(3):
            r = self.http.get(
                SPAPI_ENDPOINT_FE + path,
                params=params,
                headers={"x-amz-access-token": self._access_token(), "accept": "application/json"},
                timeout=30,
            )
            if r.status_code == 429 and attempt < 2:  # rate limited: back off and retry
                time.sleep(2 * (attempt + 1))
                continue
            if r.status_code != 200:
                raise SpApiError(f"SP-API 错误（HTTP {r.status_code}）：{r.text[:300]}")
            return r.json()
        raise SpApiError("SP-API 请求过于频繁")

    def catalog_item(self, asin: str) -> dict:
        data = self._get(
            f"/catalog/2022-04-01/items/{asin}",
            {"marketplaceIds": SPAPI_MARKETPLACE_ID_AU, "includedData": "summaries,salesRanks"},
        )
        return parse_catalog(data)

    def offers(self, asin: str) -> dict:
        data = self._get(
            f"/products/pricing/v0/items/{asin}/offers",
            {"MarketplaceId": SPAPI_MARKETPLACE_ID_AU, "ItemCondition": "New"},
        )
        return parse_offers(data)

    def product(self, asin: str) -> dict:
        out = self.catalog_item(asin)
        try:
            out.update({k: v for k, v in self.offers(asin).items() if v is not None})
        except SpApiError:
            pass  # pricing may be restricted; catalog data is still useful
        return out


def parse_catalog(data: dict) -> dict:
    summ = (data.get("summaries") or [{}])[0]
    ranks = (data.get("salesRanks") or [{}])[0]
    display = ranks.get("displayGroupRanks") or []
    classif = ranks.get("classificationRanks") or []
    out = {
        "asin": data.get("asin"),
        "title": summ.get("itemName"),
        "brand": summ.get("brand") or summ.get("brandName"),
        "bsr": display[0]["rank"] if display else None,
        "bsr_category": display[0].get("title") if display else None,
        "sub_rank": classif[0]["rank"] if classif else None,
        "sub_category": classif[0].get("title") if classif else None,
    }
    return out


def parse_offers(data: dict) -> dict:
    summary = (data.get("payload") or {}).get("Summary") or {}
    buybox = summary.get("BuyBoxPrices") or []
    lowest = summary.get("LowestPrices") or []
    src = buybox or lowest
    price = None
    if src:
        landed = src[0].get("LandedPrice") or src[0].get("ListingPrice") or {}
        price = landed.get("Amount")
    offers = summary.get("TotalOfferCount")
    return {"price": price, "offer_count": offers}
