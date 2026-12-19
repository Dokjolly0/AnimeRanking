from __future__ import annotations

import json
from datetime import date

import pytest
from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.test import Client

from api.cursor import InvalidCursorError, decode_cursor, encode_cursor
from apps.accounts.admin_site import admin_site
from apps.catalog.admin import AnimeAdmin
from apps.catalog.models import Anime, AnimeTitle, Genre
from apps.catalog.normalization import normalize_title
from apps.catalog.services import (
    CatalogPermissionError,
    CatalogValidationError,
    create_manual_anime,
)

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


def post_json(client: Client, path: str, payload: dict):
    return client.post(
        path,
        data=json.dumps(payload),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=csrf_token(client),
    )


def test_normalize_title_rules() -> None:
    assert normalize_title("  Kaguya-sama: Love Is War!! ") == "kaguya sama love is war"
    assert normalize_title("Éclair") == "eclair"
    assert normalize_title("Café  Society") == "cafe society"
    assert normalize_title("五等分の花嫁") == "五等分の花嫁"
    assert normalize_title("がっこうぐらし！") == "がっこうぐらし"
    assert normalize_title("!!!") == ""
    assert normalize_title("") == ""


def test_seed_genres_exist() -> None:
    genres = {genre.slug: genre.display_name for genre in Genre.objects.all()}
    assert genres["romance"] == "Romance"
    assert genres["comedy"] == "Commedia"
    assert genres["action"] == "Azione"
    assert len(genres) >= 15


def test_cursor_is_signed_and_rejects_tampering() -> None:
    token = encode_cursor({"v": 1, "id": 42}, salt="test.cursor")
    assert decode_cursor(token, salt="test.cursor") == {"v": 1, "id": 42}
    tampered = token[:-1] + ("A" if token[-1] != "A" else "B")
    with pytest.raises(InvalidCursorError):
        decode_cursor(tampered, salt="test.cursor")
    with pytest.raises(InvalidCursorError):
        decode_cursor(token, salt="other.salt")


def test_create_manual_anime_service_creates_titles_and_genres() -> None:
    owner = make_user("owner", superuser=True)
    anime = create_manual_anime(
        actor=owner,
        title_display="  Kaguya-sama: Love Is War!! ",
        title_original="かぐや様は告らせたい",
        alternative_titles=["Kaguya-sama wa Kokurasetai", "Kaguya-sama: Love Is War!!"],
        synopsis="Una commedia romantica.",
        cover_url="https://example.com/cover.jpg",
        format=Anime.Format.TV,
        release_status=Anime.ReleaseStatus.FINISHED,
        start_date=date(2019, 1, 12),
        episode_count=12,
        duration_minutes=24,
        genre_slugs=["romance", "comedy"],
    )

    assert anime.origin == Anime.Origin.MANUAL
    assert anime.title_display == "Kaguya-sama: Love Is War!!"
    assert anime.start_date == date(2019, 1, 12)
    assert set(anime.genres.values_list("slug", flat=True)) == {"romance", "comedy"}

    titles = list(AnimeTitle.objects.filter(anime=anime).order_by("id"))
    by_kind: dict[str, list[str]] = {}
    for title in titles:
        by_kind.setdefault(title.kind, []).append(title.normalized_title)
    assert by_kind[AnimeTitle.Kind.DISPLAY] == ["kaguya sama love is war"]
    assert by_kind[AnimeTitle.Kind.ORIGINAL] == ["かぐや様は告らせたい"]
    assert set(by_kind[AnimeTitle.Kind.SYNONYM]) == {
        "kaguya sama wa kokurasetai",
        "kaguya sama love is war",
    }


def test_create_manual_anime_service_validates_permission_and_input() -> None:
    owner = make_user("owner", superuser=True)
    regular = make_user("regular")

    with pytest.raises(CatalogPermissionError):
        create_manual_anime(actor=regular, title_display="Titolo")
    with pytest.raises(CatalogValidationError, match="obbligatorio"):
        create_manual_anime(actor=owner, title_display="   ")
    with pytest.raises(CatalogValidationError, match="Generi sconosciuti"):
        create_manual_anime(actor=owner, title_display="Titolo", genre_slugs=["inesistente"])
    with pytest.raises(CatalogValidationError, match="data di fine"):
        create_manual_anime(
            actor=owner,
            title_display="Titolo",
            start_date=date(2024, 1, 1),
            end_date=date(2023, 1, 1),
        )
    with pytest.raises(CatalogValidationError, match="episodi"):
        create_manual_anime(actor=owner, title_display="Titolo", episode_count=0)
    assert Anime.objects.count() == 0


def test_quick_add_api_owner_only_with_camel_case_contract() -> None:
    make_user("owner", superuser=True)
    make_user("regular")
    owner_client = logged_client("owner")
    payload = {
        "titleDisplay": "Kaguya-sama: Love Is War",
        "titleOriginal": "かぐや様は告らせたい",
        "alternativeTitles": ["Kaguya-sama wa Kokurasetai"],
        "format": "TV",
        "releaseStatus": "FINISHED",
        "startDate": "2019-01-12",
        "episodeCount": 12,
        "durationMinutes": 24,
        "genreSlugs": ["romance", "comedy"],
        "synopsis": "Una commedia romantica.",
        "coverUrl": "https://example.com/cover.jpg",
    }
    response = post_json(owner_client, "/api/v1/anime", payload)
    assert response.status_code == 201, response.content
    body = response.json()
    assert body["id"] == Anime.objects.get().pk
    assert body["origin"] == "MANUAL"
    assert body["titleDisplay"] == "Kaguya-sama: Love Is War"
    assert body["episodeCount"] == 12
    assert [g["slug"] for g in body["genres"]] == ["comedy", "romance"]
    assert body["genres"][0]["displayName"] == "Commedia"
    assert {t["kind"] for t in body["titles"]} == {"DISPLAY", "ORIGINAL", "SYNONYM"}

    # Utente autenticato ma non proprietario: 403, nessuna creazione.
    regular_client = logged_client("regular")
    forbidden = post_json(regular_client, "/api/v1/anime", payload)
    assert forbidden.status_code == 403
    assert Anime.objects.count() == 1

    # Non autenticato: 401.
    anonymous = Client().post(
        "/api/v1/anime", data=json.dumps(payload), content_type="application/json"
    )
    assert anonymous.status_code == 401

    # Campi extra/sconosciuti e input non validi rifiutati.
    for bad_patch in (
        {"origin": "PROVIDER"},
        {"coverUrl": "javascript:alert(1)"},
        {"episodeCount": 0},
        {"endDate": "2018-01-01"},
        {"titleDisplay": "   "},
    ):
        bad = {**payload, **bad_patch}
        result = post_json(owner_client, "/api/v1/anime", bad)
        assert result.status_code in (400, 422), bad_patch
    assert Anime.objects.count() == 1


def test_search_and_detail_api_with_signed_cursor() -> None:
    owner = make_user("owner", superuser=True)
    make_user("viewer")
    viewer_client = logged_client("viewer")

    first = create_manual_anime(
        actor=owner, title_display="Anime Alpha", genre_slugs=["action", "comedy"]
    )
    second = create_manual_anime(
        actor=owner, title_display="Anime Beta", genre_slugs=["romance"]
    )
    third = create_manual_anime(
        actor=owner, title_display="Anime Gamma", genre_slugs=["romance", "comedy"]
    )
    accented = create_manual_anime(actor=owner, title_display="Éclair: Love Story")

    # Non autenticato: 401.
    assert Client().get("/api/v1/anime/search?q=anime").status_code == 401
    assert Client().get(f"/api/v1/anime/{first.pk}").status_code == 401

    page1 = viewer_client.get("/api/v1/anime/search?q=anime&limit=2")
    assert page1.status_code == 200
    data1 = page1.json()
    assert data1["total"] == 3
    assert [item["id"] for item in data1["items"]] == [first.pk, second.pk]
    assert data1["items"][0]["titleDisplay"] == "Anime Alpha"
    assert data1["nextCursor"]

    page2 = viewer_client.get(
        f"/api/v1/anime/search?q=anime&limit=2&cursor={data1['nextCursor']}"
    )
    assert page2.status_code == 200
    data2 = page2.json()
    assert [item["id"] for item in data2["items"]] == [third.pk]
    assert data2["nextCursor"] is None

    # Cursore manomesso → 400 INVALID_CURSOR.
    tampered = data1["nextCursor"][:-1] + ("A" if data1["nextCursor"][-1] != "A" else "B")
    bad_cursor = viewer_client.get(f"/api/v1/anime/search?q=anime&cursor={tampered}")
    assert bad_cursor.status_code == 400

    # Cursore valido ma riusato con query diversa → 400.
    wrong_query = viewer_client.get(
        f"/api/v1/anime/search?q=alpha&limit=2&cursor={data1['nextCursor']}"
    )
    assert wrong_query.status_code == 400
    assert wrong_query.json()["error"]["code"] == "INVALID_CURSOR"
    assert bad_cursor.json()["error"]["code"] == "INVALID_CURSOR"
    assert bad_cursor.json()["error"]["requestId"]

    # Ricerca normalizzata: accenti e punteggiatura ignorati.
    normalized = viewer_client.get("/api/v1/anime/search?q=ECLAIR%20love!")
    assert normalized.status_code == 200
    assert [item["id"] for item in normalized.json()["items"]] == [accented.pk]

    # Query troppo corta: lista vuota senza errore.
    short = viewer_client.get("/api/v1/anime/search?q=a")
    assert short.status_code == 200
    assert short.json() == {"items": [], "total": 0, "nextCursor": None}

    detail = viewer_client.get(f"/api/v1/anime/{third.pk}")
    assert detail.status_code == 200
    detail_body = detail.json()
    assert detail_body["titleDisplay"] == "Anime Gamma"
    assert [g["slug"] for g in detail_body["genres"]] == ["comedy", "romance"]
    assert detail_body["titles"][0]["kind"] == "DISPLAY"
    assert viewer_client.get("/api/v1/anime/999999").status_code == 404


def test_catalog_models_registered_on_custom_admin_site() -> None:
    assert isinstance(admin_site._registry[Anime], AnimeAdmin)
    assert Genre in admin_site._registry


def test_genres_endpoint_requires_login_and_returns_sorted_genres() -> None:
    make_user("viewer")
    client = logged_client("viewer")
    response = client.get("/api/v1/anime/genres")
    assert response.status_code == 200
    genres = response.json()
    assert {"slug": "romance", "displayName": "Romance"} in genres
    assert {"slug": "comedy", "displayName": "Commedia"} in genres
    assert [item["displayName"] for item in genres] == sorted(
        item["displayName"] for item in genres
    )
    assert Client().get("/api/v1/anime/genres").status_code == 401
