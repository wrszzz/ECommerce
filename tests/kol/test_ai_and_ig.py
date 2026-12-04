"""Offline tests for the Claude and Instagram wrappers (no network)."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from kol import ai
from kol.config import Settings
from kol.instagram import InstagramClient, InstagramError


def settings(key="sk-test"):
    return Settings(key, "claude-opus-5-5", "tok", "123", "v23.0", "", 587, "", "", "Joseph",
                    Path(":memory:"))


def test_keywords_fallback_without_key():
    out = ai.suggest_keywords(settings(""), "Waterproof dog car seat cover")
    assert "waterproof" in out["hashtags"] and "australia" in out["hashtags"]


def test_draft_fallback_without_key():
    d = ai.draft_outreach(settings(""), "seat cover", "PawRide", {"username": "milo"}, "gift", "Joseph")
    assert "PawRide" in d["body"] and d["subject"]


def _fake_client(monkeypatch, payload, stop="end_turn"):
    import anthropic

    captured = {}

    class Msgs:
        def create(self, **kw):
            captured.update(kw)
            return SimpleNamespace(stop_reason=stop,
                                   content=[SimpleNamespace(type="text", text=json.dumps(payload))])

    class Client:
        def __init__(self, **kw):
            self.beta = SimpleNamespace(messages=Msgs())

    monkeypatch.setattr(anthropic, "Anthropic", Client)
    return captured


def test_suggest_keywords_normalises_tags(monkeypatch):
    cap = _fake_client(monkeypatch, {"hashtags": ["#DogsOfMelbourne", "road trip"],
                                     "creator_types": [], "selling_points": [], "avoid": []})
    out = ai.suggest_keywords(settings(), "x")
    assert out["hashtags"] == ["dogsofmelbourne", "roadtrip"]
    assert cap["model"] == "claude-opus-5-5"
    assert cap["fallbacks"] == "default"
    assert cap["output_config"]["format"]["type"] == "json_schema"


def test_analyse_clamps_score(monkeypatch):
    _fake_client(monkeypatch, {"niche": "", "summary_zh": "", "fit_score": 150, "fit_reason_zh": "",
                               "located_in_australia": "yes", "is_brand_or_shop": False,
                               "red_flags_zh": []})
    assert ai.analyse_profile(settings(), "p", {"username": "a"})["fit_score"] == 100


def test_refusal_raises(monkeypatch):
    _fake_client(monkeypatch, {}, stop="refusal")
    with pytest.raises(ai.AIError):
        ai.suggest_keywords(settings(), "x")


class FakeResp:
    def __init__(self, status, data):
        self.status_code, self._data = status, data
        self.content = json.dumps(data).encode()

    def json(self):
        return self._data


class FakeSession:
    def __init__(self, responses):
        self.responses, self.calls = list(responses), []

    def get(self, url, params, timeout):
        self.calls.append((url, params))
        return self.responses.pop(0)


def test_profile_parses_business_discovery():
    sess = FakeSession([FakeResp(200, {"business_discovery": {
        "username": "milo", "followers_count": 10, "media": {"data": [{"like_count": 1}]}}})])
    prof = InstagramClient(settings(), sess).profile("milo")
    assert prof["media"] == [{"like_count": 1}]
    url, params = sess.calls[0]
    assert url.endswith("/v23.0/123") and "business_discovery.username(milo)" in params["fields"]


def test_profile_error_message():
    sess = FakeSession([FakeResp(400, {"error": {"message": "Invalid user id"}})])
    with pytest.raises(InstagramError, match="Invalid user id"):
        InstagramClient(settings(), sess).profile("x")


def test_hashtag_media_two_calls():
    sess = FakeSession([FakeResp(200, {"data": [{"id": "h1"}]}),
                        FakeResp(200, {"data": [{"id": "p1", "caption": "hi"}]})])
    posts = InstagramClient(settings(), sess).hashtag_media("#DogsOfSydney")
    assert posts == [{"id": "p1", "caption": "hi", "hashtag": "dogsofsydney"}]
    assert sess.calls[0][1]["q"] == "dogsofsydney"
    assert sess.calls[1][0].endswith("/h1/top_media")


def test_hashtag_not_found():
    sess = FakeSession([FakeResp(200, {"data": []})])
    with pytest.raises(InstagramError):
        InstagramClient(settings(), sess).hashtag_id("zzz")
