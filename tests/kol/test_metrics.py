import pytest

from kol import metrics as m


def test_extract_emails_unique_lowercase():
    assert m.extract_emails("Collabs: Milo@Example.com.", "milo@example.com", None) == ["milo@example.com"]


def test_extract_emails_none():
    assert m.extract_emails("no contact here", "") == []


def test_extract_mentions_skips_emails_and_excluded():
    caps = ["Thanks @Bondi_Dog and @shop.au!", "mail me hi@x.com", "@bondi_dog again"]
    assert m.extract_mentions(caps, exclude=["@shop.au"]) == ["bondi_dog"]


def test_engagement_rate_normal():
    posts = [{"like_count": 90, "comments_count": 10}, {"like_count": 190, "comments_count": 10}]
    assert m.engagement_rate(posts, 10_000) == 1.5


def test_engagement_rate_skips_hidden_likes():
    posts = [{"like_count": None, "comments_count": 50}, {"like_count": 100, "comments_count": 0}]
    assert m.engagement_rate(posts, 1000) == 10.0


@pytest.mark.parametrize("followers", [0, None, -5])
def test_engagement_rate_no_followers(followers):
    assert m.engagement_rate([{"like_count": 1}], followers) is None


def test_engagement_rate_no_posts():
    assert m.engagement_rate([], 1000) is None


def test_engagement_rate_rounding():
    posts = [{"like_count": 1, "comments_count": 0}]
    assert m.engagement_rate(posts, 3) == 33.33


@pytest.mark.parametrize("followers,expected", [
    (None, "under-1k"), (999, "under-1k"), (1000, "nano"), (9999, "nano"),
    (10_000, "micro"), (99_999, "micro"), (100_000, "mid"), (500_000, "macro"),
    (1_000_000, "mega"),
])
def test_tier_boundaries(followers, expected):
    assert m.tier(followers) == expected


def test_au_signals_city_and_flag():
    assert set(m.au_signals("Dog mum 🇦🇺 Melbourne")) == {"🇦🇺", "melbourne"}


def test_au_signals_state_code_whole_word_only():
    assert m.au_signals("Brisbane, QLD") == ["brisbane", "QLD"]
    assert m.au_signals("I drink water and act silly")  == ["ACT"]  # documented limitation
    assert m.au_signals("water active") == []


def test_au_signals_empty():
    assert m.au_signals(None, "") == []


@pytest.mark.parametrize("rate,expected", [
    (None, 0.0), (0, 0.0), (-1, 0.0), (0.5, 15.0), (1, 30.0), (2, 50.0),
    (3, 70.0), (4.5, 85.0), (6, 100.0), (25, 100.0),
])
def test_engagement_score(rate, expected):
    assert m.engagement_score(rate) == expected


def test_overall_score_perfect_micro_au():
    assert m.overall_score(100, 6, 20_000, True) == 100.0


def test_overall_score_clamps_fit():
    assert m.overall_score(150, None, None, False) == m.overall_score(100, None, None, False)
    assert m.overall_score(-10, None, None, False) == 3.0  # only under-1k size points


def test_overall_score_prefers_micro_over_mega():
    assert m.overall_score(70, 2, 30_000, True) > m.overall_score(70, 2, 2_000_000, True)


@pytest.mark.parametrize("raw,expected", [
    ("@Milo.Dog", "milo.dog"),
    ("https://www.instagram.com/milo_dog/?hl=en", "milo_dog"),
    ("  milo  ", "milo"),
    ("not a valid name!", ""),
    ("", ""),
])
def test_clean_username(raw, expected):
    assert m.clean_username(raw) == expected
