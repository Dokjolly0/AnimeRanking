from __future__ import annotations

import json
from datetime import timedelta
from decimal import Decimal

import pytest
from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.test import Client
from django.utils import timezone

from apps.catalog.models import Anime
from apps.catalog.services import create_manual_anime
from apps.library.models import UserAnime
from apps.library.services import create_library_entry

pytestmark = pytest.mark.django_db

PASSWORD = "Str0ng-Passw0rd!2026"
HEADLESS = "/api/v1/auth/browser/v1"


def make_user(username: str, *, superuser: bool = False):
    User = get_user_model()
    email = f"{username}@example.com"
    if superuser:
        user = User.objects.create_superuser(username=username, email=email, password=PASSWORD)
    else:
        user = User.objects.create_user(username=username, email=email, password=PASSWORD)
    EmailAddress.objects.update_or_create(
        user=user, email=email, defaults={"primary": True, "verified": True}
    )
    return user


def logged_client(username: str) -> Client:
    client = Client(enforce_csrf_checks=True)
    response = client.post(
        f"{HEADLESS}/auth/login",
        data=json.dumps({"username": username, "password": PASSWORD}),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=client.get("/api/v1/auth/csrf").json()["csrfToken"],
    )
    assert response.status_code == 200, response.content
    return client


@pytest.fixture
def populated_user():
    owner = make_user("owner", superuser=True)
    user = make_user("alice")
    client = logged_client("alice")

    def anime(title: str, **kwargs) -> Anime:
        return create_manual_anime(actor=owner, title_display=title, **kwargs)

    a1 = anime(
        "Romance Uno",
        genre_slugs=["romance", "comedy"],
        format=Anime.Format.TV,
        episode_count=12,
        duration_minutes=24,
    )
    a2 = anime(
        "Romance Due",
        genre_slugs=["romance", "drama"],
        format=Anime.Format.TV,
        episode_count=11,
        duration_minutes=24,
    )
    a3 = anime(
        "Romance Tre",
        genre_slugs=["romance"],
        format=Anime.Format.TV,
        episode_count=12,
        duration_minutes=24,
    )
    a4 = anime(
        "Azione Uno",
        genre_slugs=["action"],
        format=Anime.Format.MOVIE,
        duration_minutes=None,
    )
    a5 = anime("Watchlist Alta")
    a6 = anime("Watchlist Normale")
    a7 = anime("In Pausa")
    a8 = anime("Abbandonato")

    entries: dict[str, UserAnime] = {}

    def add(key: str, anime_obj: Anime, **kwargs) -> None:
        entry, _ = create_library_entry(user, anime_obj.pk, **kwargs)
        entries[key] = entry

    add("a1", a1, status="COMPLETED", progress=12, score=Decimal("9.5"), favorite=True)
    add("a2", a2, status="COMPLETED", progress=11, score=Decimal("8.5"))
    add("a3", a3, status="WATCHING", progress=3, score=Decimal("9.0"))
    add("a4", a4, status="WATCHING", progress=2, score=Decimal("7.0"), priority="HIGH")
    add("a5", a5, status="PLANNING", priority="HIGH")
    add("a6", a6, status="PLANNING", priority="NORMAL")
    add("a7", a7, status="PAUSED")
    add("a8", a8, status="DROPPED")

    # updated_at deterministici: a4 più recente di a3.
    now = timezone.now()
    UserAnime.objects.filter(pk=entries["a4"].pk).update(updated_at=now - timedelta(minutes=1))
    UserAnime.objects.filter(pk=entries["a3"].pk).update(updated_at=now - timedelta(minutes=2))
    UserAnime.objects.filter(pk=entries["a5"].pk).update(updated_at=now - timedelta(minutes=3))
    UserAnime.objects.filter(pk=entries["a2"].pk).update(updated_at=now - timedelta(minutes=4))
    return {"user": user, "client": client, "anime": [a1, a2, a3, a4, a5, a6, a7, a8]}


def test_dashboard_and_stats_require_authentication() -> None:
    assert Client().get("/api/v1/dashboard").status_code == 401
    assert Client().get("/api/v1/stats/me").status_code == 401


def test_dashboard_returns_counts_lists_and_top_genre(populated_user) -> None:
    client = populated_user["client"]
    response = client.get("/api/v1/dashboard")
    assert response.status_code == 200, response.content
    body = response.json()

    assert body["counts"] == {
        "planning": 2,
        "watching": 2,
        "completed": 2,
        "paused": 1,
        "dropped": 1,
        "favorites": 1,
        "rated": 4,
        "total": 8,
    }
    assert body["averageScore"] == 8.5

    # In visione: più recenti prima, con anime annidato e generi.
    watching = body["watching"]
    assert [item["anime"]["titleDisplay"] for item in watching] == [
        "Azione Uno",
        "Romance Tre",
    ]
    assert [item["progress"] for item in watching] == [2, 3]
    assert watching[0]["anime"]["format"] == "MOVIE"
    assert watching[1]["anime"]["genres"][0]["slug"] == "romance"

    # Prossimi dalla watchlist: priorità alta prima, poi normale.
    next_items = body["watchlistNext"]
    assert [item["anime"]["titleDisplay"] for item in next_items] == [
        "Watchlist Alta",
        "Watchlist Normale",
    ]
    assert [item["priority"] for item in next_items] == ["HIGH", "NORMAL"]

    # Genere preferito: Romance (3 valutati, media 9.0).
    top = body["topByFavoriteGenre"]
    assert top["genre"] == {"slug": "romance", "displayName": "Romance"}
    assert top["averageScore"] == 9.0
    assert top["ratedCount"] == 3
    assert [(item["rank"], item["title"], item["score"]) for item in top["items"]] == [
        (1, "Romance Uno", 9.5),
        (2, "Romance Tre", 9.0),
        (3, "Romance Due", 8.5),
    ]


def test_stats_returns_aggregates_histogram_and_genre_preferences(populated_user) -> None:
    client = populated_user["client"]
    response = client.get("/api/v1/stats/me")
    assert response.status_code == 200, response.content
    body = response.json()

    assert body["counts"] == {
        "planning": 2,
        "watching": 2,
        "completed": 2,
        "paused": 1,
        "dropped": 1,
        "favorites": 1,
        "total": 8,
    }
    assert body["episodesWatched"] == 28
    assert body["estimatedMinutes"] == 624
    assert body["entriesWithoutDuration"] == 1
    assert body["averageScore"] == 8.5
    assert body["scoreDistribution"] == [
        {"score": 9.5, "count": 1},
        {"score": 9.0, "count": 1},
        {"score": 8.5, "count": 1},
        {"score": 7.0, "count": 1},
    ]

    preferences = body["genrePreferences"]
    assert [row["genre"]["slug"] for row in preferences] == [
        "comedy",
        "romance",
        "drama",
        "action",
    ]
    romance = next(row for row in preferences if row["genre"]["slug"] == "romance")
    assert romance == {
        "genre": {"slug": "romance", "displayName": "Romance"},
        "ratedCount": 3,
        "averageScore": 9.0,
    }
    assert preferences[0]["ratedCount"] == 1
    assert preferences[0]["averageScore"] == 9.5


def test_dashboard_stats_isolated_between_users(populated_user) -> None:
    make_user("empty")
    empty_client = logged_client("empty")
    dashboard = empty_client.get("/api/v1/dashboard")
    assert dashboard.status_code == 200
    body = dashboard.json()
    assert body["counts"] == {
        "planning": 0,
        "watching": 0,
        "completed": 0,
        "paused": 0,
        "dropped": 0,
        "favorites": 0,
        "rated": 0,
        "total": 0,
    }
    assert body["averageScore"] is None
    assert body["watching"] == []
    assert body["watchlistNext"] == []
    assert body["topByFavoriteGenre"] is None

    stats = empty_client.get("/api/v1/stats/me").json()
    assert stats["episodesWatched"] == 0
    assert stats["estimatedMinutes"] == 0
    assert stats["entriesWithoutDuration"] == 0
    assert stats["averageScore"] is None
    assert stats["scoreDistribution"] == []
    assert stats["genrePreferences"] == []


def test_top_genre_requires_three_rated_titles() -> None:
    # Utente con soli 2 titoli valutati nello stesso genere: nessun top genre.
    owner = make_user("owner2", superuser=True)
    small = make_user("small")
    small_client = logged_client("small")
    first = create_manual_anime(actor=owner, title_display="Piccolo Uno", genre_slugs=["romance"])
    second = create_manual_anime(actor=owner, title_display="Piccolo Due", genre_slugs=["romance"])
    create_library_entry(small, first.pk, score=Decimal("9.0"))
    create_library_entry(small, second.pk, score=Decimal("8.0"))

    body = small_client.get("/api/v1/dashboard").json()
    assert body["topByFavoriteGenre"] is None
    assert body["counts"]["rated"] == 2
    assert body["averageScore"] == 8.5
