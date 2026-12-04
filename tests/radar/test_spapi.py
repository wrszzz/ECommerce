from pathlib import Path

import pytest

from radar.config import Settings
from radar.spapi import SpApiClient, SpApiError, parse_catalog, parse_offers


def settings(**kw):
    base = dict(fetch_mode="off", min_delay_s=8, max_delay_s=15, daily_page_limit=5, spapi_client_id="id",
                spapi_client_secret="secret", spapi_refresh_token="rt", db_path=Path(":memory:"))
    base.update(kw)
    return Settings(**base)


CATALOG = {
    "asin": "B0TESTAAA1",
    "summaries": [{"marketplaceId": "A39IBJ37TRP1C6", "itemName": "Fictional Seat Cover", "brand": "TESTBRAND"}],
    "salesRanks": [{
        "marketplaceId": "A39IBJ37TRP1C6",
        "classificationRanks": [{"classificationId": "1", "title": "Dog Car Seat Covers", "rank": 1}],
        "displayGroupRanks": [{"websiteDisplayGroup": "pet_display_on_website", "title": "Pet Supplies", "rank": 90}],
    }],
}
OFFERS = {"payload": {"Summary": {"TotalOfferCount": 3,
                                  "BuyBoxPrices": [{"LandedPrice": {"CurrencyCode": "AUD", "Amount": 40.99}}]}}}


def test_parse_catalog_and_offers():
    c = parse_catalog(CATALOG)
    assert c == {"asin": "B0TESTAAA1", "title": "Fictional Seat Cover", "brand": "TESTBRAND", "bsr": 90,
                 "bsr_category": "Pet Supplies", "sub_rank": 1, "sub_category": "Dog Car Seat Covers"}
    assert parse_offers(OFFERS) == {"price": 40.99, "offer_count": 3}
    assert parse_catalog({})["bsr"] is None
    assert parse_offers({}) == {"price": None, "offer_count": None}


class Resp:
    def __init__(self, status, data):
        self.status_code, self._data, self.text = status, data, str(data)

    def json(self):
        return self._data


class FakeHttp:
    def __init__(self):
        self.calls = []

    def post(self, url, data, timeout):
        self.calls.append(("POST", url))
        return Resp(200, {"access_token": "tok", "expires_in": 3600})

    def get(self, url, params, headers, timeout):
        self.calls.append(("GET", url))
        assert headers["x-amz-access-token"] == "tok"
        return Resp(200, CATALOG if "/catalog/" in url else OFFERS)


def test_client_product_merges_catalog_and_offers():
    http = FakeHttp()
    p = SpApiClient(settings(), session=http).product("B0TESTAAA1")
    assert p["bsr"] == 90 and p["price"] == 40.99
    assert sum(1 for c in http.calls if c[0] == "POST") == 1  # token reused


def test_client_requires_keys():
    with pytest.raises(SpApiError):
        SpApiClient(settings(spapi_refresh_token=""))
