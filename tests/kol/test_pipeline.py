from pathlib import Path

from kol import demo, pipeline
from kol.config import Settings

FIX = Path(__file__).parent / "fixtures"


def no_key_settings() -> Settings:
    return Settings("", "claude-opus-5-5", "", "", "v23.0", "", 587, "", "", "Joseph", Path(":memory:"))


def test_usernames_from_csv_with_header():
    data = (FIX / "modash_export.csv").read_bytes()
    assert pipeline.usernames_from_csv(data) == ["milo_dog", "sarah.dogmum", "pupventures"]


def test_usernames_from_csv_no_header():
    assert pipeline.usernames_from_csv(b"@a_one\nb.two\n@a_one\n") == ["a_one", "b.two"]


def test_usernames_from_csv_bad_header_skipped():
    assert pipeline.usernames_from_csv("名字 列\n@x_y\n".encode()) == ["x_y"]


def test_usernames_from_csv_empty():
    assert pipeline.usernames_from_csv(b"") == []


def test_build_record_demo_without_ai():
    prof = demo.profile("demo_bondi_border_collie")
    rec = pipeline.build_record(no_key_settings(), "dog seat cover", prof, "demo")
    assert rec["emails"] == ["milo.collie@example.com"]
    assert "sydney" in rec["au_signals"]
    assert rec["tier"] == "micro"
    assert 0 <= rec["score"] <= 100
    assert rec["engagement"] is not None


def test_build_record_brand_capped(monkeypatch):
    from kol import ai

    monkeypatch.setattr(ai, "analyse_profile", lambda *a: {
        "niche": "pet shop", "summary_zh": "", "fit_score": 95, "fit_reason_zh": "",
        "located_in_australia": "yes", "is_brand_or_shop": True, "red_flags_zh": []})
    rec = pipeline.build_record(no_key_settings(), "p", demo.profile("demo_petshop_au"), "demo")
    assert rec["fit_score"] == 20
