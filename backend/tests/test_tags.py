"""Test API e dominio v0.2: tag personali, spoiler, filtri libreria/ranking."""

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
from apps.library.services import create_library_entry
from apps.tags.models import PersonalTag, UserAnimeTag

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


@pytest.fixture
def make_anime(owner):
    def _make(title: str, **kwargs) -> Anime:
        return create_manual_anime(actor=owner, title_display=title, **kwargs)

    return _make


def test_tag_crud_normalization_validation_and_csrf(alice, bob) -> None:
    assert Client().get("/api/v1/tags").status_code == 401
    created = call(
        alice, "post", "/api/v1/tags", {"name": "  Slow Burn ", "color": "#ff8800", "spoiler": True}
    )
    assert created.status_code == 201, created.content
    tag = created.json()
    assert tag["name"] == "Slow Burn"
    assert tag["color"] == "#FF8800"
    assert tag["spoiler"] is True
    assert PersonalTag.objects.get(pk=tag["id"]).normalized_name == "slow burn"

    duplicate = call(alice, "post", "/api/v1/tags", {"name": "slow-burn"})
    assert duplicate.status_code == 400
    assert duplicate.json()["error"]["code"] == "VALIDATION_ERROR"

    # Stesso nome consentito per un altro utente: i tag sono privati.
    assert call(bob, "post", "/api/v1/tags", {"name": "slow burn"}).status_code == 201
    assert len(alice.get("/api/v1/tags").json()) == 1

    for bad in (
        {"name": "   "},
        {"name": "x" * 61},
        {"name": "Colore", "color": "rosso"},
        {"name": "Colore2", "color": "#12345"},
    ):
        response = call(alice, "post", "/api/v1/tags", bad)
        assert response.status_code == 400, bad

    updated = call(
        alice,
        "patch",
        f"/api/v1/tags/{tag['id']}",
        {"name": "Comfort Anime", "color": "", "spoiler": False},
    )
    assert updated.status_code == 200, updated.content
    assert updated.json()["name"] == "Comfort Anime"
    assert updated.json()["color"] == ""
    assert updated.json()["spoiler"] is False

    call(alice, "post", "/api/v1/tags", {"name": "Altro"})
    conflict = call(alice, "patch", f"/api/v1/tags/{tag['id']}", {"name": "altro"})
    assert conflict.status_code == 400

    # Bob non può modificare né cancellare i tag di Alice (404 neutro).
    assert call(bob, "patch", f"/api/v1/tags/{tag['id']}", {"name": "Hack"}).status_code == 404
    assert call(bob, "delete", f"/api/v1/tags/{tag['id']}").status_code == 404
    assert PersonalTag.objects.filter(pk=tag["id"], name="Comfort Anime").exists()

    # Senza CSRF nessuna mutazione.
    no_csrf = Client(enforce_csrf_checks=True)
    no_csrf.force_login(get_user_model().objects.get(username="alice"))
    rejected = no_csrf.post(
        "/api/v1/tags",
        data=json.dumps({"name": "NoCsrf"}),
        content_type="application/json",
    )
    assert rejected.status_code == 403
    assert not PersonalTag.objects.filter(name="NoCsrf").exists()

    assert call(alice, "delete", f"/api/v1/tags/{tag['id']}").status_code == 204
    assert not PersonalTag.objects.filter(pk=tag["id"]).exists()


def test_assign_tags_isolation_replace_and_delete_keeps_anime(
    alice, bob, owner, make_anime
) -> None:
    alice_user = get_user_model().objects.get(username="alice")
    anime = make_anime("Tag Anime", episode_count=12)
    entry, _ = create_library_entry(alice_user, anime.pk)

    t1 = call(alice, "post", "/api/v1/tags", {"name": "comfort"}).json()
    t2 = call(alice, "post", "/api/v1/tags", {"name": "da riguardare", "spoiler": True}).json()
    bob_tag = call(bob, "post", "/api/v1/tags", {"name": "bob tag"}).json()

    assert alice.get(f"/api/v1/library/{anime.pk}/tags").json() == []
    assigned = call(
        alice, "put", f"/api/v1/library/{anime.pk}/tags", {"tagIds": [t1["id"], t2["id"]]}
    )
    assert assigned.status_code == 200, assigned.content
    assert {item["name"] for item in assigned.json()} == {"comfort", "da riguardare"}

    # Sostituzione completa.
    replaced = call(alice, "put", f"/api/v1/library/{anime.pk}/tags", {"tagIds": [t2["id"]]})
    assert [item["id"] for item in replaced.json()] == [t2["id"]]
    assert UserAnimeTag.objects.filter(user_anime_id=entry.pk).count() == 1

    # Tag di altri utenti o record non propri -> 404, nessuna modifica.
    foreign_tag = call(
        alice, "put", f"/api/v1/library/{anime.pk}/tags", {"tagIds": [bob_tag["id"]]}
    )
    assert foreign_tag.status_code == 404
    assert [item["id"] for item in alice.get(f"/api/v1/library/{anime.pk}/tags").json()] == [
        t2["id"]
    ]
    assert bob.get(f"/api/v1/library/{anime.pk}/tags").status_code == 404
    bob_put = call(
        bob, "put", f"/api/v1/library/{anime.pk}/tags", {"tagIds": [bob_tag["id"]]}
    )
    assert bob_put.status_code == 404
    assert call(alice, "put", "/api/v1/library/999999/tags", {"tagIds": []}).status_code == 404

    # Cancellare il tag non elimina l'anime né il record personale.
    assert call(alice, "delete", f"/api/v1/tags/{t2['id']}").status_code == 204
    assert Anime.objects.filter(pk=anime.pk).exists()
    assert UserAnime.objects.filter(pk=entry.pk).exists()
    assert alice.get(f"/api/v1/library/{anime.pk}/tags").json() == []
    assert call(alice, "put", f"/api/v1/library/{anime.pk}/tags", {"tagIds": []}).status_code == 200


def test_tag_makes_romance_criterion_applicable(alice, owner, make_anime) -> None:
    alice_user = get_user_model().objects.get(username="alice")
    anime = make_anime("Tag Romance Action", genre_slugs=["action"])
    create_library_entry(alice_user, anime.pk)
    rejected = call(
        alice,
        "put",
        f"/api/v1/library/{anime.pk}/secondary-ratings",
        {"scores": {"romance_relationship": 8.5}},
    )
    assert rejected.status_code == 400

    tag = call(alice, "post", "/api/v1/tags", {"name": "Relazione romantica"}).json()
    call(alice, "put", f"/api/v1/library/{anime.pk}/tags", {"tagIds": [tag["id"]]})
    body = alice.get(f"/api/v1/library/{anime.pk}/secondary-ratings").json()
    by_key = {item["criterionKey"]: item for item in body["items"]}
    assert by_key["romance_relationship"]["applicable"] is True
    accepted = call(
        alice,
        "put",
        f"/api/v1/library/{anime.pk}/secondary-ratings",
        {"scores": {"romance_relationship": 8.5}},
    )
    assert accepted.status_code == 200, accepted.content
    assert accepted.json()["averageScore"] == 8.5

    # Rimuovendo il tag pertinente il criterio torna non applicabile.
    call(alice, "put", f"/api/v1/library/{anime.pk}/tags", {"tagIds": []})
    body = alice.get(f"/api/v1/library/{anime.pk}/secondary-ratings").json()
    by_key = {item["criterionKey"]: item for item in body["items"]}
    assert by_key["romance_relationship"]["applicable"] is False


def test_library_filters_by_tags_mode_spoiler_and_cursor(alice, owner, make_anime) -> None:
    alice_user = get_user_model().objects.get(username="alice")
    a = make_anime("Tag Lib A")
    b = make_anime("Tag Lib B")
    c = make_anime("Tag Lib C")
    for anime in (a, b, c):
        create_library_entry(alice_user, anime.pk)
    slow = call(alice, "post", "/api/v1/tags", {"name": "slow burn"}).json()
    comfort = call(alice, "post", "/api/v1/tags", {"name": "comfort"}).json()
    spoiler = call(alice, "post", "/api/v1/tags", {"name": "finale forte", "spoiler": True}).json()
    call(alice, "put", f"/api/v1/library/{a.pk}/tags", {"tagIds": [slow["id"], comfort["id"]]})
    call(alice, "put", f"/api/v1/library/{b.pk}/tags", {"tagIds": [slow["id"], spoiler["id"]]})
    call(alice, "put", f"/api/v1/library/{c.pk}/tags", {"tagIds": []})

    def titles(url: str) -> list[str]:
        response = alice.get(url)
        assert response.status_code == 200, (url, response.content)
        return sorted(item["anime"]["titleDisplay"] for item in response.json()["items"])

    assert titles(f"/api/v1/library?tags={slow['id']}&tagMode=all") == [
        "Tag Lib A",
        "Tag Lib B",
    ]
    assert titles(f"/api/v1/library?tags={slow['id']}&tagMode=any") == [
        "Tag Lib A",
        "Tag Lib B",
    ]
    # AND: entrambi i tag; OR: almeno uno.
    assert titles(f"/api/v1/library?tags={slow['id']},{comfort['id']}&tagMode=all") == [
        "Tag Lib A"
    ]
    assert titles(f"/api/v1/library?tags={slow['id']},{comfort['id']}&tagMode=any") == [
        "Tag Lib A",
        "Tag Lib B",
    ]
    # Nessun duplicato anche con più tag corrispondenti.
    both_any = alice.get(
        f"/api/v1/library?tags={slow['id']},{comfort['id']}&tagMode=any&limit=50"
    ).json()
    assert len(both_any["items"]) == 2
    assert both_any["total"] == 2

    assert titles("/api/v1/library?spoilerTags=only") == ["Tag Lib B"]
    assert titles("/api/v1/library?spoilerTags=exclude") == ["Tag Lib A", "Tag Lib C"]
    assert titles("/api/v1/library?spoilerTags=include") == [
        "Tag Lib A",
        "Tag Lib B",
        "Tag Lib C",
    ]

    for bad in (
        "/api/v1/library?tags=abc",
        "/api/v1/library?tags=99999",
        "/api/v1/library?tagMode=nessuno",
        "/api/v1/library?spoilerTags=forse",
    ):
        response = alice.get(bad)
        assert response.status_code == 400, bad
        assert response.json()["error"]["code"] == "VALIDATION_ERROR"

    page1 = alice.get(f"/api/v1/library?tags={slow['id']}&limit=1")
    cursor = page1.json()["nextCursor"]
    assert cursor
    page2 = alice.get(f"/api/v1/library?tags={slow['id']}&limit=1&cursor={cursor}")
    assert page2.status_code == 200
    assert len(page2.json()["items"]) == 1
    tampered = alice.get(f"/api/v1/library?tags={comfort['id']}&limit=1&cursor={cursor}")
    assert tampered.status_code == 400
    assert tampered.json()["error"]["code"] == "INVALID_CURSOR"


def test_rankings_filter_by_tags_for_personal_criterion_and_external(
    alice, bob, owner, make_anime
) -> None:
    alice_user = get_user_model().objects.get(username="alice")
    a = make_anime("Tag Rank A", genre_slugs=["romance"], start_date=date(2021, 1, 1))
    b = make_anime("Tag Rank B", genre_slugs=["romance"], start_date=date(2022, 1, 1))
    c = make_anime("Tag Rank C", genre_slugs=["romance"], start_date=date(2023, 1, 1))
    for anime, score in ((a, "9.5"), (b, "8.5"), (c, "9.0")):
        entry, _ = create_library_entry(alice_user, anime.pk)
        from apps.library.services import update_library_entry

        update_library_entry(alice_user, anime.pk, version=entry.version, score=Decimal(score))
        ref = link_external_ref(anime=anime, provider="fake", external_id=f"tag-{anime.pk}")
        record_external_rating(
            ref,
            ProviderRating(
                raw_score=Decimal(int(float(score) * 10)),
                raw_scale_min=Decimal("0"),
                raw_scale_max=Decimal("100"),
                vote_count=100,
                fetched_at=FETCHED_AT,
            ),
        )
    slow = call(alice, "post", "/api/v1/tags", {"name": "slow"}).json()
    spoiler = call(alice, "post", "/api/v1/tags", {"name": "spoiler", "spoiler": True}).json()
    bob_tag = call(bob, "post", "/api/v1/tags", {"name": "bob"}).json()
    call(alice, "put", f"/api/v1/library/{a.pk}/tags", {"tagIds": [slow["id"]]})
    call(alice, "put", f"/api/v1/library/{b.pk}/tags", {"tagIds": [slow["id"], spoiler["id"]]})
    call(
        alice,
        "put",
        f"/api/v1/library/{a.pk}/secondary-ratings",
        {"scores": {"plot": 9.0}},
    )
    call(
        alice,
        "put",
        f"/api/v1/library/{b.pk}/secondary-ratings",
        {"scores": {"plot": 7.0}},
    )
    call(
        alice,
        "put",
        f"/api/v1/library/{c.pk}/secondary-ratings",
        {"scores": {"plot": 8.0}},
    )

    def rank_titles(url: str) -> list[str]:
        response = alice.get(url)
        assert response.status_code == 200, (url, response.content)
        return [item["title"] for item in response.json()["items"]]

    assert rank_titles(f"/api/v1/rankings?source=personal&tags={slow['id']}") == [
        "Tag Rank A",
        "Tag Rank B",
    ]
    assert rank_titles("/api/v1/rankings?source=personal&spoilerTags=exclude") == [
        "Tag Rank A",
        "Tag Rank C",
    ]
    assert rank_titles("/api/v1/rankings?source=personal&spoilerTags=only") == ["Tag Rank B"]
    assert rank_titles(f"/api/v1/rankings?source=criterion&criterion=plot&tags={slow['id']}") == [
        "Tag Rank A",
        "Tag Rank B",
    ]
    assert rank_titles(f"/api/v1/rankings?source=external&tags={slow['id']}") == [
        "Tag Rank A",
        "Tag Rank B",
    ]
    assert rank_titles("/api/v1/rankings?source=external&spoilerTags=exclude") == [
        "Tag Rank A",
        "Tag Rank C",
    ]

    for bad in (
        f"/api/v1/rankings?source=personal&tags={bob_tag['id']}",
        "/api/v1/rankings?source=personal&tags=abc",
        "/api/v1/rankings?source=personal&tagMode=x",
        "/api/v1/rankings?source=personal&spoilerTags=x",
    ):
        response = alice.get(bad)
        assert response.status_code == 400, bad
        assert response.json()["error"]["code"] == "VALIDATION_ERROR"

    page1 = alice.get(f"/api/v1/rankings?source=personal&tags={slow['id']}&limit=1")
    cursor = page1.json()["nextCursor"]
    assert cursor
    page2 = alice.get(
        f"/api/v1/rankings?source=personal&tags={slow['id']}&limit=1&cursor={cursor}"
    )
    assert page2.status_code == 200
    assert [item["title"] for item in page2.json()["items"]] == ["Tag Rank B"]
    wrong_filter = alice.get(
        f"/api/v1/rankings?source=personal&tags={slow['id']}&tagMode=any&limit=1&cursor={cursor}"
    )
    assert wrong_filter.status_code == 400
    assert wrong_filter.json()["error"]["code"] == "INVALID_CURSOR"


def test_export_includes_only_own_tags_and_secondary_ratings(alice, bob, owner, make_anime) -> None:
    alice_user = get_user_model().objects.get(username="alice")
    bob_user = get_user_model().objects.get(username="bob")
    anime = make_anime("Export Tag Anime")
    create_library_entry(alice_user, anime.pk)
    create_library_entry(bob_user, anime.pk)
    alice_tag = call(alice, "post", "/api/v1/tags", {"name": "comfort", "color": "#112233"}).json()
    bob_tag = call(bob, "post", "/api/v1/tags", {"name": "segreto bob"}).json()
    call(alice, "put", f"/api/v1/library/{anime.pk}/tags", {"tagIds": [alice_tag["id"]]})
    call(bob, "put", f"/api/v1/library/{anime.pk}/tags", {"tagIds": [bob_tag["id"]]})
    call(alice, "put", f"/api/v1/library/{anime.pk}/secondary-ratings", {"scores": {"plot": 8.0}})

    response = alice.get("/api/v1/me/export")
    assert response.status_code == 200
    text = response.content.decode("utf-8")
    assert "segreto bob" not in text
    entry = json.loads(text)["entries"][0]
    assert entry["tags"] == [
        {
            "id": alice_tag["id"],
            "name": "comfort",
            "color": "#112233",
            "spoiler": False,
            "normalizedName": "comfort",
        }
    ]
    assert entry["secondaryRatings"] == [{"criterionKey": "plot", "score": 8.0}]
    assert entry["secondaryRatingsAverage"] == 8.0

    bob_entry = json.loads(bob.get("/api/v1/me/export").content)["entries"][0]
    assert [tag["name"] for tag in bob_entry["tags"]] == ["segreto bob"]
    assert bob_entry["secondaryRatings"] == []
