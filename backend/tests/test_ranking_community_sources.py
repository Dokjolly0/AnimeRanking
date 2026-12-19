"""Test v0.3: ranking differenza community e hidden gems, filtri, cursori, collezioni."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.test import Client

from apps.catalog.models import Anime
from apps.catalog.providers.base import ProviderRating
from apps.catalog.services import (
    create_manual_anime,
    link_external_ref,
    record_external_rating,
)
from apps.library.models import UserAnime
from apps.library.services import create_library_entry, update_library_entry

pytestmark = pytest.mark.django_db

PASSWORD = "Str0ng-Passw0rd!2026"
HEADLESS = "/api/v1/auth/browser/v1"
FETCHED_AT = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)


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


def csrf_token(client: Client) -> str:
    return client.get("/api/v1/auth/csrf").json()["csrfToken"]


def logged_client(username: str) -> Client:
    client = Client(enforce_csrf_checks=True)
    response = client.post(
        f"{HEADLESS}/auth/login",
        data=json.dumps({"username": username, "password": PASSWORD}),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=csrf_token(client),
    )
    assert response.status_code == 200, response.content
    return client


def call(client: Client, method: str, path: str, payload: dict | None = None, **extra):
    return getattr(client, method)(
        path,
        data=json.dumps(payload if payload is not None else {}),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=csrf_token(client),
        **extra,
    )


@pytest.fixture
def owner():
    return make_user("owner", superuser=True)


@pytest.fixture
def alice():
    make_user("alice")
    return logged_client("alice")


@pytest.fixture
def bob():
    make_user("bob")
    return logged_client("bob")


def _external(
    anime: Anime,
    external_id: str,
    *,
    raw: int,
    provider: str = "fake",
    votes: int | None = 500,
    popularity: float | None = 1000.0,
) -> None:
    ref = link_external_ref(anime=anime, provider=provider, external_id=external_id)
    record_external_rating(
        ref,
        ProviderRating(
            raw_score=Decimal(raw),
            raw_scale_min=Decimal("0"),
            raw_scale_max=Decimal("100"),
            vote_count=votes,
            popularity=Decimal(str(popularity)) if popularity is not None else None,
            fetched_at=FETCHED_AT,
        ),
    )


def _set_score(user, anime: Anime, score: str, **kwargs) -> UserAnime:
    entry, _ = create_library_entry(user, anime.pk, **kwargs)
    return update_library_entry(
        user, anime.pk, version=entry.version, score=Decimal(score)
    )


def test_difference_ranking_values_filters_cursor_and_isolation(
    alice, bob, owner
) -> None:
    alice_user = get_user_model().objects.get(username="alice")
    fixtures = [
        ("Diff Alfa", 85, "9.5", "fake", 2021),
        ("Diff Beta", 89, "8.8", "fake", 2022),
        ("Diff Gamma", 90, "9.2", "fake", 2023),
        ("Diff Epsilon", 80, "9.0", "altro", 2020),
        ("Diff Zeta", 85, "8.5", "fake", 2024),
    ]
    anime_by_title: dict[str, Anime] = {}
    for title, raw, personal, provider, year in fixtures:
        anime = create_manual_anime(
            actor=owner,
            title_display=title,
            format=Anime.Format.TV,
            start_date=date(year, 1, 1),
            genre_slugs=["romance"] if title != "Diff Zeta" else ["action"],
            episode_count=12,
        )
        _external(anime, f"diff-{title}", raw=raw, provider=provider)
        anime_by_title[title] = anime
        _set_score(
            alice_user,
            anime,
            personal,
            status="COMPLETED" if title in ("Diff Alfa", "Diff Beta") else "WATCHING",
            favorite=title == "Diff Alfa",
        )
    delta = create_manual_anime(
        actor=owner, title_display="Diff Delta", format=Anime.Format.TV, start_date=date(2024, 1, 1)
    )
    _set_score(alice_user, delta, "9.4")
    tag = call(alice, "post", "/api/v1/tags", {"name": "preferito"}).json()
    call(
        alice,
        "put",
        f"/api/v1/library/{anime_by_title['Diff Alfa'].pk}/tags",
        {"tagIds": [tag["id"]]},
    )

    response = alice.get("/api/v1/rankings?source=difference")
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["source"] == "difference"
    assert body["scope"] == "community-difference:local-catalog"
    assert body["scoreScale"] == {"min": -10, "max": 10}
    assert body["total"] == 5
    # Delta senza voto esterno è escluso (mai 0 inventato).
    assert [item["title"] for item in body["items"]] == [
        "Diff Alfa",
        "Diff Epsilon",
        "Diff Gamma",
        "Diff Zeta",
        "Diff Beta",
    ]
    assert [item["rank"] for item in body["items"]] == [1, 2, 3, 4, 5]
    assert [item["difference"] for item in body["items"]] == [1.0, 1.0, 0.2, 0.0, -0.1]
    assert [item["personalScore"] for item in body["items"]] == [9.5, 9.0, 9.2, 8.5, 8.8]
    assert [item["externalScore"] for item in body["items"]] == [8.5, 8.0, 9.0, 8.5, 8.9]
    assert body["items"][0]["externalProvider"] == "fake"
    assert body["items"][1]["externalProvider"] == "altro"

    def titles(url: str) -> list[str]:
        res = alice.get(url)
        assert res.status_code == 200, (url, res.content)
        return [item["title"] for item in res.json()["items"]]

    assert titles("/api/v1/rankings?source=difference&differenceSign=above") == [
        "Diff Alfa",
        "Diff Epsilon",
        "Diff Gamma",
    ]
    assert titles("/api/v1/rankings?source=difference&differenceSign=positive") == [
        "Diff Alfa",
        "Diff Epsilon",
        "Diff Gamma",
    ]
    assert titles("/api/v1/rankings?source=difference&differenceSign=below") == ["Diff Beta"]
    assert titles("/api/v1/rankings?source=difference&differenceSign=negative") == ["Diff Beta"]
    assert titles("/api/v1/rankings?source=difference&differenceSign=equal") == ["Diff Zeta"]
    assert titles("/api/v1/rankings?source=difference&provider=fake") == [
        "Diff Alfa",
        "Diff Gamma",
        "Diff Zeta",
        "Diff Beta",
    ]
    assert titles("/api/v1/rankings?source=difference&provider=altro") == ["Diff Epsilon"]
    assert titles("/api/v1/rankings?source=difference&genres=romance&status=COMPLETED") == [
        "Diff Alfa",
        "Diff Beta",
    ]
    assert titles("/api/v1/rankings?source=difference&favorite=true") == ["Diff Alfa"]
    assert titles(f"/api/v1/rankings?source=difference&tags={tag['id']}") == ["Diff Alfa"]
    assert titles("/api/v1/rankings?source=difference&spoilerTags=exclude") == [
        "Diff Alfa",
        "Diff Epsilon",
        "Diff Gamma",
        "Diff Zeta",
        "Diff Beta",
    ]

    # Paginazione keyset con differenza decimale e posizioni coerenti.
    page1 = alice.get("/api/v1/rankings?source=difference&limit=2").json()
    assert [item["title"] for item in page1["items"]] == ["Diff Alfa", "Diff Epsilon"]
    cursor = page1["nextCursor"]
    assert cursor
    page2 = alice.get(f"/api/v1/rankings?source=difference&limit=2&cursor={cursor}").json()
    assert [item["rank"] for item in page2["items"]] == [3, 4]
    assert [item["title"] for item in page2["items"]] == ["Diff Gamma", "Diff Zeta"]
    cursor2 = page2["nextCursor"]
    page3 = alice.get(f"/api/v1/rankings?source=difference&limit=2&cursor={cursor2}").json()
    assert [item["rank"] for item in page3["items"]] == [5]
    assert [item["title"] for item in page3["items"]] == ["Diff Beta"]
    assert page3["nextCursor"] is None

    wrong_filter = alice.get(
        f"/api/v1/rankings?source=difference&differenceSign=above&limit=2&cursor={cursor}"
    )
    assert wrong_filter.status_code == 400
    assert wrong_filter.json()["error"]["code"] == "INVALID_CURSOR"
    wrong_source = alice.get(f"/api/v1/rankings?source=personal&limit=2&cursor={cursor}")
    assert wrong_source.status_code == 400
    tampered = cursor[:-3] + ("aaa" if not cursor.endswith("aaa") else "bbb")
    assert alice.get(f"/api/v1/rankings?source=difference&cursor={tampered}").status_code == 400

    for bad in (
        "/api/v1/rankings?source=difference&differenceSign=forse",
        "/api/v1/rankings?source=personal&differenceSign=above",
        "/api/v1/rankings?source=personal&minExternalScore=8",
        "/api/v1/rankings?source=external&maxPopularity=10",
        "/api/v1/rankings?source=personal&minVoteCount=10",
    ):
        res = alice.get(bad)
        assert res.status_code == 400, bad
        assert res.json()["error"]["code"] == "VALIDATION_ERROR"

    # Isolamento: Bob non vede i dati di Alice.
    bob_body = bob.get("/api/v1/rankings?source=difference").json()
    assert bob_body["total"] == 0
    assert bob_body["items"] == []


def test_hidden_gems_thresholds_filters_cursor_and_validation(alice, owner) -> None:
    gems: dict[str, Anime] = {}

    def add(
        title: str,
        *,
        raw: int,
        votes: int | None,
        popularity: float | None,
        provider: str = "fake",
        year: int = 2020,
        genre: str = "romance",
    ) -> Anime:
        anime = create_manual_anime(
            actor=owner,
            title_display=title,
            format=Anime.Format.TV,
            start_date=date(year, 1, 1),
            genre_slugs=[genre],
        )
        _external(
            anime,
            f"gem-{title}",
            raw=raw,
            votes=votes,
            popularity=popularity,
            provider=provider,
        )
        gems[title] = anime
        return anime

    gem_one = add("Gem Uno", raw=88, votes=300, popularity=1200, year=2020)
    add("Gem Due", raw=92, votes=150, popularity=800, year=2021)
    add("Gem Bassa Pop", raw=90, votes=100, popularity=4900, year=2022)
    add("Gem Popolare", raw=95, votes=2000, popularity=5001, year=2023)
    add("Gem Pochi Voti", raw=91, votes=99, popularity=100, year=2024)
    add("Gem Score Basso", raw=79, votes=500, popularity=100, year=2024)
    add("Gem Senza Pop", raw=89, votes=500, popularity=None, year=2024)
    add("Gem Senza Voti", raw=89, votes=None, popularity=100, year=2024)
    add("Gem Altro Provider", raw=99, votes=1000, popularity=50, provider="altro")

    alice_user = get_user_model().objects.get(username="alice")
    create_library_entry(alice_user, gem_one.pk, status="COMPLETED", favorite=True)
    tag = call(alice, "post", "/api/v1/tags", {"name": "gemma"}).json()
    call(alice, "put", f"/api/v1/library/{gem_one.pk}/tags", {"tagIds": [tag["id"]]})

    response = alice.get("/api/v1/rankings?source=hidden-gems")
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["source"] == "hidden-gems"
    assert body["scope"] == (
        "hidden-gems:local-catalog:minScore=8.0,maxPopularity=5000.0,minVotes=100"
    )
    assert body["total"] == 4
    assert [item["title"] for item in body["items"]] == [
        "Gem Altro Provider",
        "Gem Due",
        "Gem Bassa Pop",
        "Gem Uno",
    ]
    assert [item["externalScore"] for item in body["items"]] == [9.9, 9.2, 9.0, 8.8]
    assert [item["externalVoteCount"] for item in body["items"]] == [1000, 150, 100, 300]
    assert [item["externalPopularity"] for item in body["items"]] == [50.0, 800.0, 4900.0, 1200.0]

    def titles(url: str) -> list[str]:
        res = alice.get(url)
        assert res.status_code == 200, (url, res.content)
        return [item["title"] for item in res.json()["items"]]

    assert titles(
        "/api/v1/rankings?source=hidden-gems&minExternalScore=9.0&maxPopularity=1000&minVoteCount=150"
    ) == ["Gem Altro Provider", "Gem Due"]
    assert titles(
        "/api/v1/rankings?source=hidden-gems&minExternalScore=9.0&maxPopularity=1000"
        "&minVoteCount=150&provider=fake"
    ) == ["Gem Due"]
    assert titles("/api/v1/rankings?source=hidden-gems&maxPopularity=5000&provider=fake") == [
        "Gem Due",
        "Gem Bassa Pop",
        "Gem Uno",
    ]
    assert titles("/api/v1/rankings?source=hidden-gems&status=COMPLETED&favorite=true") == [
        "Gem Uno"
    ]
    assert titles(f"/api/v1/rankings?source=hidden-gems&tags={tag['id']}") == ["Gem Uno"]
    assert titles("/api/v1/rankings?source=hidden-gems&genres=action") == []

    page1 = alice.get("/api/v1/rankings?source=hidden-gems&limit=2").json()
    assert [item["title"] for item in page1["items"]] == ["Gem Altro Provider", "Gem Due"]
    cursor = page1["nextCursor"]
    assert cursor
    page2 = alice.get(
        f"/api/v1/rankings?source=hidden-gems&limit=2&cursor={cursor}"
    ).json()
    assert [item["rank"] for item in page2["items"]] == [3, 4]
    assert [item["title"] for item in page2["items"]] == ["Gem Bassa Pop", "Gem Uno"]
    wrong_threshold = alice.get(
        f"/api/v1/rankings?source=hidden-gems&minExternalScore=9.0&limit=2&cursor={cursor}"
    )
    assert wrong_threshold.status_code == 400
    assert wrong_threshold.json()["error"]["code"] == "INVALID_CURSOR"

    for bad, expected_status in (
        ("/api/v1/rankings?source=hidden-gems&minExternalScore=11", (400, 422)),
        ("/api/v1/rankings?source=hidden-gems&maxPopularity=0", (400,)),
        ("/api/v1/rankings?source=hidden-gems&minVoteCount=-1", (400, 422)),
        ("/api/v1/rankings?source=personal&minExternalScore=8", (400,)),
    ):
        res = alice.get(bad)
        assert res.status_code in expected_status, (bad, res.status_code, res.content)


def test_dynamic_collections_support_difference_and_hidden_gems(alice, owner) -> None:
    alice_user = get_user_model().objects.get(username="alice")
    good = create_manual_anime(
        actor=owner,
        title_display="Coll Gem",
        format=Anime.Format.TV,
        start_date=date(2021, 1, 1),
        genre_slugs=["romance"],
    )
    second = create_manual_anime(
        actor=owner,
        title_display="Coll Diff",
        format=Anime.Format.TV,
        start_date=date(2022, 1, 1),
        genre_slugs=["romance"],
    )
    for anime in (good, second):
        _external(anime, f"coll-{anime.pk}", raw=85, votes=200, popularity=500)
        _set_score(alice_user, anime, "9.5")

    def make_dynamic(filter_config: dict):
        return call(
            alice,
            "post",
            "/api/v1/collections",
            {"name": "Dinamica v0.3", "kind": "DYNAMIC", "filterConfig": filter_config},
        )

    diff = make_dynamic(
        {"source": "difference", "differenceSign": "above", "provider": "fake"}
    )
    assert diff.status_code == 201, diff.content
    diff_body = diff.json()
    assert diff_body["filterConfig"]["differenceSign"] == "above"
    results = alice.get(f"/api/v1/collections/{diff_body['id']}/results").json()
    assert results["source"] == "difference"
    assert results["scope"] == "community-difference:provider=fake"
    assert results["scoreScale"] == {"min": -10, "max": 10}
    assert [item["title"] for item in results["items"]] == ["Coll Diff", "Coll Gem"]
    assert [item["difference"] for item in results["items"]] == [1.0, 1.0]
    assert [item["rank"] for item in results["items"]] == [1, 2]

    # Paginazione dinamica difference.
    page1 = alice.get(f"/api/v1/collections/{diff_body['id']}/results?limit=1").json()
    assert [item["rank"] for item in page1["items"]] == [1]
    page2 = alice.get(
        f"/api/v1/collections/{diff_body['id']}/results?limit=1&cursor={page1['nextCursor']}"
    ).json()
    assert [item["rank"] for item in page2["items"]] == [2]
    assert [item["title"] for item in page2["items"]] == ["Coll Gem"]

    hidden = make_dynamic(
        {
            "source": "hidden-gems",
            "minExternalScore": 9.0,
            "maxPopularity": 1000,
            "minVoteCount": 100,
        }
    )
    assert hidden.status_code == 201, hidden.content
    hidden_body = hidden.json()
    assert hidden_body["filterConfig"]["minExternalScore"] == 9.0
    hidden_results = alice.get(f"/api/v1/collections/{hidden_body['id']}/results").json()
    assert hidden_results["source"] == "hidden-gems"
    assert hidden_results["scope"].startswith("hidden-gems:local-catalog:minScore=9.0")
    assert hidden_results["items"] == []

    hidden_ok = make_dynamic(
        {
            "source": "hidden-gems",
            "minExternalScore": 8.0,
            "maxPopularity": 1000,
            "minVoteCount": 100,
        }
    ).json()
    hidden_ok_results = alice.get(
        f"/api/v1/collections/{hidden_ok['id']}/results?limit=1"
    ).json()
    assert hidden_ok_results["total"] == 2
    cursor = hidden_ok_results["nextCursor"]
    assert cursor
    hidden_page2 = alice.get(
        f"/api/v1/collections/{hidden_ok['id']}/results?limit=1&cursor={cursor}"
    ).json()
    assert [item["rank"] for item in hidden_page2["items"]] == [2]

    for bad_config in (
        {"source": "difference", "differenceSign": "forse"},
        {"source": "personal", "differenceSign": "above"},
        {"source": "personal", "minExternalScore": 8.5},
        {"source": "hidden-gems", "minExternalScore": 11},
        {"source": "hidden-gems", "minExternalScore": "alto"},
        {"source": "hidden-gems", "maxPopularity": 0},
        {"source": "hidden-gems", "minVoteCount": -5},
        {"source": "hidden-gems", "minVoteCount": 1.5},
    ):
        res = make_dynamic(bad_config)
        assert res.status_code == 400, (bad_config, res.content)
        assert res.json()["error"]["code"] == "VALIDATION_ERROR"
