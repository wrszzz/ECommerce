"""Fictional sample data so the app can be tried before any API keys exist.

All accounts below are made up (usernames start with 'demo_')."""

from __future__ import annotations

import random

_PEOPLE = [
    ("demo_bondi_border_collie", "Milo the Border Collie", 18400,
     "Milo 🐾 Bondi beach zoomies & road trips 🇦🇺 Sydney | collabs: milo.collie@example.com"),
    ("demo_melb_dogmum", "Sarah | Dog Mum", 7200,
     "Melbourne dog mum of 2 rescue greyhounds. Weekend drives along the Great Ocean Road 🚗"),
    ("demo_qld_pupventures", "Pupventures QLD", 42100,
     "Camping & 4WD with our kelpie 🐕 Brisbane, QLD. hello@pupventures.example.com"),
    ("demo_perth_fitmum", "Jess | Fit Mum Perth", 25600,
     "PT & mum of 3 💪 Home workouts, weighted vest walks. Perth WA. jess.fit@example.com"),
    ("demo_petshop_au", "Paws Pet Supplies", 88000,
     "Australia's favourite online pet store 🛒 Free shipping over $79"),
    ("demo_london_doodle", "Bertie the Cavoodle", 120500,
     "London's fluffiest cavoodle ☕️ UK | mgmt@example.co.uk"),
    ("demo_adelaide_hikes", "Tom Hikes SA", 3100,
     "Adelaide Hills trails with my staffy Ruby. Gear reviews 🥾"),
]

_CAPTIONS = [
    "Road trip ready! Milo loves his window seat 🚗 #dogsofinstagram #roadtripaustralia",
    "Muddy paws after the beach again 😅 back seat is a disaster #dogsofsydney",
    "Weekend camping in the Glass House Mountains with @demo_qld_pupventures crew",
    "Morning walk with a 10kg vest, legs are jelly #fitmum #weightedvest",
    "Shop the new range now, link in bio #petshop",
    "Sunday brunch in Shoreditch with Bertie ☕️",
    "New harness review: comfy for long hikes? #dogsofadelaide",
]


def hashtag_posts(tag: str) -> list[dict]:
    rnd = random.Random(tag)
    posts = []
    for i, cap in enumerate(_CAPTIONS):
        posts.append({
            "id": f"demo{i}",
            "caption": f"{cap} @{_PEOPLE[i][0]}",
            "like_count": rnd.randint(80, 3000),
            "comments_count": rnd.randint(2, 120),
            "permalink": "https://www.instagram.com/",
            "media_type": "IMAGE",
            "timestamp": "2026-11-20T10:00:00+0000",
            "hashtag": tag,
        })
    return posts


def profile(username: str) -> dict:
    for u, name, followers, bio in _PEOPLE:
        if u == username:
            rnd = random.Random(u)
            rate = rnd.uniform(0.008, 0.06)
            media = [{
                "caption": rnd.choice(_CAPTIONS),
                "like_count": int(followers * rate * rnd.uniform(0.7, 1.3)),
                "comments_count": int(followers * rate * 0.05),
            } for _ in range(12)]
            return {
                "username": u, "name": name, "biography": bio, "website": "",
                "followers_count": followers, "follows_count": rnd.randint(200, 1500),
                "media_count": rnd.randint(150, 900), "media": media,
            }
    raise KeyError(username)


def usernames() -> list[str]:
    return [p[0] for p in _PEOPLE]
