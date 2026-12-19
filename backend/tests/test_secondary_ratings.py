"""Test API e dominio v0.2: criteri secondari, media, applicabilità, ranking."""

from __future__ import annotations

import json
from decimal import Decimal

import pytest
from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.test import Client

from apps.catalog.models import Anime
from apps.catalog.services import create_manual_anime
from apps.library.services import create_library_entry
from apps.ratings.models import RatingCriterion, UserAnimeRating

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


def test_criteria_are_seeded_in_documented_order(alice) -> None:
    response = alice.get("/api/v1/rating-criteria")
    assert response.status_code == 200
    keys = [item["key"] for item in response.json()]
    assert keys == [
        "plot",
        "characters",
        "animation",
        "soundtrack",
        "emotional_impact",
        "romance_relationship",
        "ending",
    ]
    assert RatingCriterion.objects.count() == 7
    assert Client().get("/api/v1/rating-criteria").status_code == 401


def test_secondary_ratings_average_does_not_override_main_score(alice, owner, make_anime) -> None:
    anime = make_anime("Criteri Media", episode_count=12, genre_slugs=["romance", "comedy"])
    alice_user = get_user_model().objects.get(username="alice")
    from apps.library.services import update_library_entry

    entry, _ = create_library_entry(alice_user, anime.pk)
    update_library_entry(alice_user, anime.pk, version=entry.version, score=Decimal("9.5"))

    empty = alice.get(f"/api/v1/library/{anime.pk}/secondary-ratings")
    assert empty.status_code == 200, empty.content
    body = empty.json()
    assert body["animeId"] == anime.pk
    assert body["compiledCount"] == 0
    assert body["averageScore"] is None
    assert all(item["score"] is None for item in body["items"])
    by_key = {item["criterionKey"]: item for item in body["items"]}
    assert by_key["plot"]["label"] == "Trama"
    assert by_key["romance_relationship"]["applicable"] is True
    assert by_key["ending"]["applicable"] is True

    response = call(
        alice,
        "put",
        f"/api/v1/library/{anime.pk}/secondary-ratings",
        {"scores": {"plot": 8.0, "characters": "9,5", "animation": "9.0"}},
    )
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["compiledCount"] == 3
    # (80 + 95 + 90) / 3 / 10 = 8.833... -> 8.83
    assert body["averageScore"] == 8.83
    scores = {item["criterionKey"]: item["score"] for item in body["items"]}
    assert scores["plot"] == 8.0
    assert scores["characters"] == 9.5
    assert scores["animation"] == 9.0
    assert UserAnimeRating.objects.filter(user_anime_id=entry.pk).count() == 3

    # Il voto principale resta indipendente e invariato.
    tracking = alice.get(f"/api/v1/library/{anime.pk}").json()
    assert tracking["score"] == 9.5
    assert tracking["version"] == 2

    # Aggiornamento parziale + cancellazione con null.
    response = call(
        alice,
        "put",
        f"/api/v1/library/{anime.pk}/secondary-ratings",
        {"scores": {"plot": None, "characters": "9,0"}},
    )
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["compiledCount"] == 2
    assert body["averageScore"] == 9.0
    scores = {item["criterionKey"]: item["score"] for item in body["items"]}
    assert scores["plot"] is None
    assert scores["characters"] == 9.0
    assert scores["animation"] == 9.0
    assert UserAnimeRating.objects.filter(user_anime_id=entry.pk).count() == 2


def test_secondary_ratings_validation_and_romance_applicability(
    alice, owner, make_anime
) -> None:
    user = get_user_model().objects.get(username="alice")
    non_romance = make_anime("Criteri Non Romance", genre_slugs=["action"])
    create_library_entry(user, non_romance.pk)

    body = alice.get(f"/api/v1/library/{non_romance.pk}/secondary-ratings").json()
    by_key = {item["criterionKey"]: item for item in body["items"]}
    assert by_key["plot"]["applicable"] is True
    assert by_key["romance_relationship"]["applicable"] is False

    rejected = call(
        alice,
        "put",
        f"/api/v1/library/{non_romance.pk}/secondary-ratings",
        {"scores": {"romance_relationship": 8.0, "plot": 7.0}},
    )
    assert rejected.status_code == 400
    assert rejected.json()["error"]["code"] == "VALIDATION_ERROR"
    # Nessuna scrittura parziale dopo il rifiuto.
    assert UserAnimeRating.objects.count() == 0

    for bad in ({"plot": 9.95}, {"plot": 0.9}, {"plot": 10.1}, {"plot": True}, {"plot": "abc"}):
        response = call(
            alice,
            "put",
            f"/api/v1/library/{non_romance.pk}/secondary-ratings",
            {"scores": bad},
        )
        assert response.status_code == 400, (bad, response.content)

    unknown = call(
        alice,
        "put",
        f"/api/v1/library/{non_romance.pk}/secondary-ratings",
        {"scores": {"sconosciuto": 8.0}},
    )
    assert unknown.status_code == 400

    extra = call(
        alice,
        "put",
        f"/api/v1/library/{non_romance.pk}/secondary-ratings",
        {"scores": {"plot": 8.0}, "extra": 1},
    )
    assert extra.status_code in (400, 422)
    extra_field = call(
        alice,
        "put",
        f"/api/v1/library/{non_romance.pk}/secondary-ratings",
        {"scores": {"plot": 8.0, "userId": 99}},
    )
    assert extra_field.status_code in (400, 422)

    inactive = RatingCriterion.objects.get(key="ending")
    inactive.active = False
    inactive.save(update_fields=["active"])
    response = call(
        alice,
        "put",
        f"/api/v1/library/{non_romance.pk}/secondary-ratings",
        {"scores": {"ending": 8.0}},
    )
    assert response.status_code == 400
    keys = [item["key"] for item in alice.get("/api/v1/rating-criteria").json()]
    assert "ending" not in keys


def test_secondary_ratings_require_own_entry_and_no_csrf(alice, bob, owner, make_anime) -> None:
    anime = make_anime("Criteri Isolamento")
    anon = Client()
    assert anon.get(f"/api/v1/library/{anime.pk}/secondary-ratings").status_code == 401
    assert (
        call(alice, "put", f"/api/v1/library/{anime.pk}/secondary-ratings", {"scores": {"plot": 8}})
        .status_code
        == 404
    )

    alice_user = get_user_model().objects.get(username="alice")
    create_library_entry(alice_user, anime.pk)
    ok = call(
        alice,
        "put",
        f"/api/v1/library/{anime.pk}/secondary-ratings",
        {"scores": {"plot": 8.0}},
    )
    assert ok.status_code == 200

    # Bob non ha il record: non vede né modifica i voti di Alice.
    assert bob.get(f"/api/v1/library/{anime.pk}/secondary-ratings").status_code == 404
    assert (
        call(bob, "put", f"/api/v1/library/{anime.pk}/secondary-ratings", {"scores": {"plot": 5}})
        .status_code
        == 404
    )
    assert UserAnimeRating.objects.get().score_tenths == 80

    # Mutazione senza CSRF rifiutata, nessuna modifica.
    no_csrf = Client(enforce_csrf_checks=True)
    no_csrf.force_login(alice_user)
    rejected = no_csrf.put(
        f"/api/v1/library/{anime.pk}/secondary-ratings",
        data=json.dumps({"scores": {"plot": 4.0}}),
        content_type="application/json",
    )
    assert rejected.status_code == 403
    assert UserAnimeRating.objects.get().score_tenths == 80


def test_criterion_ranking_and_cursor_validation(alice, bob, owner, make_anime) -> None:
    user = get_user_model().objects.get(username="alice")
    a = make_anime("Criterio Alfa", genre_slugs=["romance"], start_date=None)
    b = make_anime("Criterio Beta", genre_slugs=["romance"], start_date=None)
    c = make_anime("Criterio Gamma", genre_slugs=["action"], start_date=None)
    for anime in (a, b, c):
        create_library_entry(user, anime.pk)
    call(
        alice,
        "put",
        f"/api/v1/library/{a.pk}/secondary-ratings",
        {"scores": {"plot": 9.0, "characters": 7.0}},
    )
    call(
        alice,
        "put",
        f"/api/v1/library/{b.pk}/secondary-ratings",
        {"scores": {"plot": "8,5", "characters": 9.5}},
    )
    call(alice, "put", f"/api/v1/library/{c.pk}/secondary-ratings", {"scores": {"plot": 9.0}})

    # Anche Bob compila plot: non deve comparire nel ranking di Alice.
    bob_user = get_user_model().objects.get(username="bob")
    d = make_anime("Criterio Bob")
    create_library_entry(bob_user, d.pk)
    call(bob, "put", f"/api/v1/library/{d.pk}/secondary-ratings", {"scores": {"plot": 10.0}})

    response = alice.get("/api/v1/rankings?source=criterion&criterion=plot")
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["source"] == "criterion"
    assert body["scope"] == "my-criterion:plot"
    assert body["criterionKey"] == "plot"
    assert body["criterionLabel"] == "Trama"
    assert body["total"] == 3
    # 9.0 (Alfa, titolo prima), 9.0 (Gamma), 8.5 (Beta)
    assert [item["title"] for item in body["items"]] == [
        "Criterio Alfa",
        "Criterio Gamma",
        "Criterio Beta",
    ]
    assert [item["criterionScore"] for item in body["items"]] == [9.0, 9.0, 8.5]
    assert all(item["criterionKey"] == "plot" for item in body["items"])
    assert [item["rank"] for item in body["items"]] == [1, 2, 3]

    characters = alice.get("/api/v1/rankings?source=criterion&criterion=characters")
    assert [item["title"] for item in characters.json()["items"]] == [
        "Criterio Beta",
        "Criterio Alfa",
    ]

    # Filtri comuni applicati prima della paginazione.
    romance = alice.get("/api/v1/rankings?source=criterion&criterion=plot&genres=romance")
    assert [item["title"] for item in romance.json()["items"]] == [
        "Criterio Alfa",
        "Criterio Beta",
    ]
    page1 = alice.get("/api/v1/rankings?source=criterion&criterion=plot&limit=2")
    cursor = page1.json()["nextCursor"]
    assert cursor
    page2 = alice.get(f"/api/v1/rankings?source=criterion&criterion=plot&limit=2&cursor={cursor}")
    assert [item["rank"] for item in page2.json()["items"]] == [3]
    assert [item["title"] for item in page2.json()["items"]] == ["Criterio Beta"]

    # Cursore valido per plot ma riusato con altri filtri/criterio -> INVALID_CURSOR.
    wrong_criterion = alice.get(
        f"/api/v1/rankings?source=criterion&criterion=characters&limit=2&cursor={cursor}"
    )
    assert wrong_criterion.status_code == 400
    assert wrong_criterion.json()["error"]["code"] == "INVALID_CURSOR"
    wrong_filter = alice.get(
        f"/api/v1/rankings?source=criterion&criterion=plot&genres=action&limit=2&cursor={cursor}"
    )
    assert wrong_filter.status_code == 400
    assert wrong_filter.json()["error"]["code"] == "INVALID_CURSOR"

    for path in (
        "/api/v1/rankings?source=criterion",
        "/api/v1/rankings?source=criterion&criterion=inesistente",
        "/api/v1/rankings?source=personal&criterion=plot",
    ):
        bad = alice.get(path)
        assert bad.status_code == 400, path
        assert bad.json()["error"]["code"] == "VALIDATION_ERROR"
