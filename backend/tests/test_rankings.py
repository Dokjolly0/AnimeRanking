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
from apps.library.services import create_library_entry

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


def _add_external(anime: Anime, provider: str, external_id: str, raw_score: int, votes: int):
    ref = link_external_ref(anime=anime, provider=provider, external_id=external_id)
    record_external_rating(
        ref,
        ProviderRating(
            raw_score=Decimal(raw_score),
            raw_scale_min=Decimal("0"),
            raw_scale_max=Decimal("100"),
            vote_count=votes,
            fetched_at=FETCHED_AT,
        ),
    )


@pytest.fixture
def dataset():
    owner = make_user("owner", superuser=True)
    viewer = make_user("viewer")
    make_user("other_viewer")
    viewer_client = logged_client("viewer")

    a = create_manual_anime(
        actor=owner,
        title_display="Titolo A",
        genre_slugs=["romance", "comedy"],
        format=Anime.Format.TV,
        start_date=date(2021, 1, 1),
    )
    b = create_manual_anime(
        actor=owner,
        title_display="Titolo B",
        genre_slugs=["romance", "drama"],
        format=Anime.Format.TV,
        start_date=date(2022, 1, 1),
    )
    c = create_manual_anime(
        actor=owner,
        title_display="Titolo C",
        genre_slugs=["romance", "comedy"],
        format=Anime.Format.TV,
        start_date=date(2023, 1, 1),
    )
    d = create_manual_anime(
        actor=owner,
        title_display="Titolo D",
        genre_slugs=["fantasy", "adventure"],
        format=Anime.Format.MOVIE,
        start_date=date(2024, 1, 1),
    )

    create_library_entry(viewer, a.pk, status="WATCHING", score=Decimal("9.5"))
    create_library_entry(viewer, b.pk, status="COMPLETED", score=Decimal("8.8"))
    create_library_entry(viewer, c.pk, status="COMPLETED", score=Decimal("9.2"), favorite=True)
    create_library_entry(viewer, d.pk, status="COMPLETED", score=Decimal("9.4"))

    _add_external(a, "fake", "fake-a", 85, 1200)
    _add_external(b, "fake", "fake-b", 89, 300)
    _add_external(c, "fake", "fake-c", 90, 900)
    _add_external(d, "fake", "fake-d", 93, 50)
    return {"a": a, "b": b, "c": c, "d": d, "client": viewer_client, "viewer": viewer}


def _titles(response) -> list[str]:
    return [item["title"] for item in response.json()["items"]]


def test_personal_ranking_general_genre_filters_and_scope(dataset) -> None:
    client = dataset["client"]
    assert Client().get("/api/v1/rankings?source=personal").status_code == 401

    default = client.get("/api/v1/rankings?source=personal")
    assert default.status_code == 200, default.content
    body = default.json()
    assert body["source"] == "personal"
    assert body["scope"] == "my-rated-anime"
    assert body["scoreScale"] == {"min": 1, "max": 10}
    assert body["updatedAt"]
    assert body["total"] == 4
    assert [item["title"] for item in body["items"]] == [
        "Titolo A",
        "Titolo D",
        "Titolo C",
        "Titolo B",
    ]
    assert [item["rank"] for item in body["items"]] == [1, 2, 3, 4]
    assert [item["personalScore"] for item in body["items"]] == [9.5, 9.4, 9.2, 8.8]
    assert all(item["externalScore"] is None for item in body["items"])
    assert body["nextCursor"] is None
    assert body["items"][0]["animeId"] == dataset["a"].pk

    # Genere singolo (AND implicito).
    romance = client.get("/api/v1/rankings?source=personal&genres=romance")
    assert _titles(romance) == ["Titolo A", "Titolo C", "Titolo B"]

    # AND: tutti i generi richiesti.
    romance_comedy = client.get(
        "/api/v1/rankings?source=personal&genres=romance,comedy&genreMode=all"
    )
    assert _titles(romance_comedy) == ["Titolo A", "Titolo C"]
    assert romance_comedy.json()["total"] == 2

    # OR: almeno un genere, senza duplicati.
    romance_fantasy = client.get(
        "/api/v1/rankings?source=personal&genres=romance,fantasy&genreMode=any"
    )
    assert _titles(romance_fantasy) == ["Titolo A", "Titolo D", "Titolo C", "Titolo B"]
    assert romance_fantasy.json()["total"] == 4

    no_duplicates = client.get(
        "/api/v1/rankings?source=personal&genres=romance,comedy&genreMode=any"
    )
    assert _titles(no_duplicates) == ["Titolo A", "Titolo C", "Titolo B"]
    assert no_duplicates.json()["total"] == 3

    # Formato, anno, stato personale, preferiti e combinazioni.
    # Isolamento: il ranking personale di un altro utente è vuoto.
    other_client = logged_client("other_viewer")
    other_ranking = other_client.get("/api/v1/rankings?source=personal")
    assert other_ranking.status_code == 200
    assert other_ranking.json()["total"] == 0
    assert other_ranking.json()["items"] == []

    assert _titles(client.get("/api/v1/rankings?source=personal&format=TV")) == [
        "Titolo A",
        "Titolo C",
        "Titolo B",
    ]
    assert _titles(client.get("/api/v1/rankings?source=personal&yearFrom=2023")) == [
        "Titolo D",
        "Titolo C",
    ]
    assert _titles(client.get("/api/v1/rankings?source=personal&yearTo=2022")) == [
        "Titolo A",
        "Titolo B",
    ]
    completed = client.get("/api/v1/rankings?source=personal&status=COMPLETED")
    assert _titles(completed) == ["Titolo D", "Titolo C", "Titolo B"]
    favorites = client.get("/api/v1/rankings?source=personal&favorite=true")
    assert _titles(favorites) == ["Titolo C"]

    combined = client.get("/api/v1/rankings?source=personal&genres=romance&status=COMPLETED")
    assert _titles(combined) == ["Titolo C", "Titolo B"]
    assert combined.json()["total"] == 2


def test_external_ranking_values_scope_and_filters(dataset) -> None:
    client = dataset["client"]

    external = client.get("/api/v1/rankings?source=external")
    assert external.status_code == 200, external.content
    body = external.json()
    assert body["source"] == "external"
    assert body["scope"] == "external-snapshots:local-catalog"
    assert body["total"] == 4
    assert [item["title"] for item in body["items"]] == [
        "Titolo D",
        "Titolo C",
        "Titolo B",
        "Titolo A",
    ]
    assert [item["rank"] for item in body["items"]] == [1, 2, 3, 4]
    assert [item["externalScore"] for item in body["items"]] == [9.3, 9.0, 8.9, 8.5]
    assert [item["externalVoteCount"] for item in body["items"]] == [50, 900, 300, 1200]
    assert all(item["externalProvider"] == "fake" for item in body["items"])
    assert all(item["personalScore"] is None for item in body["items"])

    romance = client.get("/api/v1/rankings?source=external&genres=romance")
    assert _titles(romance) == ["Titolo C", "Titolo B", "Titolo A"]

    with_provider = client.get("/api/v1/rankings?source=external&provider=fake")
    assert with_provider.status_code == 200
    assert with_provider.json()["scope"] == "external-snapshots:provider=fake"
    assert with_provider.json()["total"] == 4

    other_provider = client.get("/api/v1/rankings?source=external&provider=altro")
    assert other_provider.status_code == 200
    assert other_provider.json()["total"] == 0
    assert other_provider.json()["items"] == []

    completed = client.get("/api/v1/rankings?source=external&status=COMPLETED")
    assert _titles(completed) == ["Titolo D", "Titolo C", "Titolo B"]

    tv_only = client.get("/api/v1/rankings?source=external&format=TV&genreMode=all")
    assert _titles(tv_only) == ["Titolo C", "Titolo B", "Titolo A"]


def test_tie_breaks_are_deterministic_for_personal_and_external() -> None:
    owner = make_user("owner", superuser=True)
    user = make_user("tieuser")
    client = logged_client("tieuser")

    zeta = create_manual_anime(actor=owner, title_display="Zeta Love")
    alfa = create_manual_anime(actor=owner, title_display="Alfa Love")
    create_library_entry(user, zeta.pk, score=Decimal("9.0"))
    create_library_entry(user, alfa.pk, score=Decimal("9.0"))

    # Stesso voto: spareggio per titolo normalizzato crescente.
    personal = client.get("/api/v1/rankings?source=personal")
    assert _titles(personal) == ["Alfa Love", "Zeta Love"]

    # Esterno: stesso score → vote_count decrescente; a parità di voti → titolo.
    ext_zeta = create_manual_anime(actor=owner, title_display="Zeta External")
    ext_alfa = create_manual_anime(actor=owner, title_display="Alfa External")
    ext_equal_b = create_manual_anime(actor=owner, title_display="Beta External")
    ext_equal_a = create_manual_anime(actor=owner, title_display="Alfa External Due")
    _add_external(ext_zeta, "fake", "tie-zeta", 80, 10)
    _add_external(ext_alfa, "fake", "tie-alfa", 80, 500)
    _add_external(ext_equal_b, "fake", "tie-eq-b", 80, 500)
    _add_external(ext_equal_a, "fake", "tie-eq-a", 80, 500)

    external = client.get("/api/v1/rankings?source=external")
    assert _titles(external) == [
        "Alfa External",
        "Alfa External Due",
        "Beta External",
        "Zeta External",
    ]


def test_ranking_pagination_cursor_tampering_and_validation(dataset) -> None:
    client = dataset["client"]

    page1 = client.get("/api/v1/rankings?source=personal&limit=2")
    assert page1.status_code == 200
    data1 = page1.json()
    assert data1["total"] == 4
    assert [item["title"] for item in data1["items"]] == ["Titolo A", "Titolo D"]
    assert [item["rank"] for item in data1["items"]] == [1, 2]
    assert data1["nextCursor"]

    page2 = client.get(f"/api/v1/rankings?source=personal&limit=2&cursor={data1['nextCursor']}")
    assert page2.status_code == 200
    data2 = page2.json()
    assert [item["title"] for item in data2["items"]] == ["Titolo C", "Titolo B"]
    assert [item["rank"] for item in data2["items"]] == [3, 4]
    assert data2["nextCursor"] is None
    assert data2["total"] == 4

    # Cursore manomesso → 400 INVALID_CURSOR.
    cursor = data1["nextCursor"]
    tampered = cursor[:-1] + ("A" if cursor[-1] != "A" else "B")
    bad = client.get(f"/api/v1/rankings?source=personal&limit=2&cursor={tampered}")
    assert bad.status_code == 400
    assert bad.json()["error"]["code"] == "INVALID_CURSOR"

    # Cursore di un filtro riusato con un altro filtro o altra sorgente → 400.
    wrong_filter = client.get(
        f"/api/v1/rankings?source=personal&genres=romance&limit=2&cursor={cursor}"
    )
    assert wrong_filter.status_code == 400
    assert wrong_filter.json()["error"]["code"] == "INVALID_CURSOR"

    wrong_source = client.get(f"/api/v1/rankings?source=external&limit=2&cursor={cursor}")
    assert wrong_source.status_code == 400
    assert wrong_source.json()["error"]["code"] == "INVALID_CURSOR"

    # Paginazione esterna con limit=1: rank contigui e ordine stabile.
    titles: list[str] = []
    ranks: list[int] = []
    next_cursor = None
    for _ in range(4):
        url = "/api/v1/rankings?source=external&limit=1"
        if next_cursor:
            url += f"&cursor={next_cursor}"
        response = client.get(url)
        assert response.status_code == 200
        payload = response.json()
        titles.extend(item["title"] for item in payload["items"])
        ranks.extend(item["rank"] for item in payload["items"])
        next_cursor = payload["nextCursor"]
    assert titles == ["Titolo D", "Titolo C", "Titolo B", "Titolo A"]
    assert ranks == [1, 2, 3, 4]

    # Parametri non validi.
    for url in (
        "/api/v1/rankings?source=personal&genreMode=or",
        "/api/v1/rankings?source=personal&genres=inesistente",
        "/api/v1/rankings?source=personal&yearFrom=2024&yearTo=2020",
        "/api/v1/rankings?source=sconosciuta",
        "/api/v1/rankings?source=personal&format=UNKNOWN_INVALID",
        "/api/v1/rankings?source=personal&yearFrom=abc",
    ):
        response = client.get(url)
        assert response.status_code in (400, 422), (url, response.status_code)

    too_large = client.get("/api/v1/rankings?source=personal&limit=100")
    assert too_large.status_code == 422
