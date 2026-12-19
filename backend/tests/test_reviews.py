"""Test API e dominio v0.2: recensioni separate dalle note private, spoiler e privacy."""

from __future__ import annotations

import json

import pytest
from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.test import Client

from apps.catalog.models import Anime
from apps.catalog.services import create_manual_anime
from apps.library.models import UserAnime
from apps.library.services import create_library_entry
from apps.ratings.models import Review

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


def test_review_crud_private_by_default_and_separate_from_note(
    alice, owner, make_anime
) -> None:
    user = get_user_model().objects.get(username="alice")
    anime = make_anime("Recensione Anime", episode_count=12)
    create_library_entry(user, anime.pk, private_note="Nota privata distinta")

    assert Client().get(f"/api/v1/library/{anime.pk}/review").status_code == 401
    assert alice.get(f"/api/v1/library/{anime.pk}/review").status_code == 404

    created = call(
        alice,
        "put",
        f"/api/v1/library/{anime.pk}/review",
        {"body": "  Un romance intenso.\r\nFinale riuscito.  "},
    )
    assert created.status_code == 200, created.content
    body = created.json()
    assert body["body"] == "Un romance intenso.\nFinale riuscito."
    assert body["spoiler"] is False
    assert body["visibility"] == "PRIVATE"
    assert body["createdAt"] and body["updatedAt"]
    assert Review.objects.count() == 1

    fetched = alice.get(f"/api/v1/library/{anime.pk}/review")
    assert fetched.status_code == 200
    assert fetched.json()["body"] == "Un romance intenso.\nFinale riuscito."

    updated = call(
        alice,
        "put",
        f"/api/v1/library/{anime.pk}/review",
        {"body": "Aggiornata con spoiler.", "spoiler": True, "visibility": "FRIENDS"},
    )
    assert updated.status_code == 200, updated.content
    body = updated.json()
    assert body["body"] == "Aggiornata con spoiler."
    assert body["spoiler"] is True
    assert body["visibility"] == "FRIENDS"
    assert Review.objects.count() == 1

    # La nota privata resta separata e invariata.
    tracking = alice.get(f"/api/v1/library/{anime.pk}").json()
    assert tracking["privateNote"] == "Nota privata distinta"

    deleted = call(alice, "delete", f"/api/v1/library/{anime.pk}/review")
    assert deleted.status_code == 204
    assert alice.get(f"/api/v1/library/{anime.pk}/review").status_code == 404
    assert call(alice, "delete", f"/api/v1/library/{anime.pk}/review").status_code == 404
    # Il record personale resta.
    assert UserAnime.objects.filter(user=user, anime=anime).exists()


def test_review_validation_and_csrf(alice, owner, make_anime) -> None:
    user = get_user_model().objects.get(username="alice")
    anime = make_anime("Recensione Validazione")
    create_library_entry(user, anime.pk)
    path = f"/api/v1/library/{anime.pk}/review"

    for bad in (
        {"body": "   "},
        {"body": "x" * 10001},
        {"body": "ok", "visibility": "AMICI"},
        {"body": "ok", "spoiler": "forse"},
        {"body": "ok", "extra": 1},
    ):
        response = call(alice, "put", path, bad)
        assert response.status_code in (400, 422), (bad, response.content)
    assert Review.objects.count() == 0

    # Body con markup resta testo semplice (nessuna esecuzione/sanitizzazione lato server).
    raw = "<script>alert('x')</script> & <b>testo</b>"
    accepted = call(alice, "put", path, {"body": raw})
    assert accepted.status_code == 200
    assert accepted.json()["body"] == raw

    no_csrf = Client(enforce_csrf_checks=True)
    no_csrf.force_login(user)
    rejected = no_csrf.put(
        path,
        data=json.dumps({"body": "Senza csrf"}),
        content_type="application/json",
    )
    assert rejected.status_code == 403
    assert Review.objects.get().body == raw
    rejected_delete = no_csrf.delete(path)
    assert rejected_delete.status_code == 403
    assert Review.objects.count() == 1


def test_review_isolation_and_requires_own_entry(alice, bob, owner, make_anime) -> None:
    anime = make_anime("Recensione Isolamento")
    alice_user = get_user_model().objects.get(username="alice")
    bob_user = get_user_model().objects.get(username="bob")

    # Alice non ha il record -> 404 anche in scrittura.
    assert alice.get(f"/api/v1/library/{anime.pk}/review").status_code == 404
    assert (
        call(alice, "put", f"/api/v1/library/{anime.pk}/review", {"body": "No"}).status_code
        == 404
    )

    create_library_entry(alice_user, anime.pk)
    create_library_entry(bob_user, anime.pk)
    assert (
        call(
            alice,
            "put",
            f"/api/v1/library/{anime.pk}/review",
            {"body": "Recensione segreta di Alice", "visibility": "PUBLIC", "spoiler": True},
        ).status_code
        == 200
    )

    # Bob ha lo stesso anime ma un record separato: non vede la recensione di Alice.
    bob_get = bob.get(f"/api/v1/library/{anime.pk}/review")
    assert bob_get.status_code == 404
    bob_delete = call(bob, "delete", f"/api/v1/library/{anime.pk}/review")
    assert bob_delete.status_code == 404
    bob_put = call(bob, "put", f"/api/v1/library/{anime.pk}/review", {"body": "Recensione di Bob"})
    assert bob_put.status_code == 200
    assert Review.objects.count() == 2
    assert Review.objects.get(user_anime__user=alice_user).body == "Recensione segreta di Alice"
    assert Review.objects.get(user_anime__user=bob_user).body == "Recensione di Bob"


def test_export_includes_only_own_review(alice, bob, owner, make_anime) -> None:
    anime = make_anime("Recensione Export")
    alice_user = get_user_model().objects.get(username="alice")
    bob_user = get_user_model().objects.get(username="bob")
    create_library_entry(alice_user, anime.pk)
    create_library_entry(bob_user, anime.pk)
    call(
        alice,
        "put",
        f"/api/v1/library/{anime.pk}/review",
        {"body": "Testo recensione di Alice", "spoiler": True, "visibility": "FRIENDS"},
    )
    call(
        bob,
        "put",
        f"/api/v1/library/{anime.pk}/review",
        {"body": "Testo segreto di Bob", "visibility": "PRIVATE"},
    )

    alice_export = alice.get("/api/v1/me/export")
    assert alice_export.status_code == 200
    text = alice_export.content.decode("utf-8")
    assert "Testo segreto di Bob" not in text
    entry = json.loads(text)["entries"][0]
    assert entry["review"]["body"] == "Testo recensione di Alice"
    assert entry["review"]["spoiler"] is True
    assert entry["review"]["visibility"] == "FRIENDS"
    assert entry["review"]["createdAt"] and entry["review"]["updatedAt"]

    bob_entry = json.loads(bob.get("/api/v1/me/export").content)["entries"][0]
    assert bob_entry["review"]["body"] == "Testo segreto di Bob"

    # Un record senza recensione esporta review null.
    other = make_anime("Recensione Export Senza")
    create_library_entry(alice_user, other.pk)
    entries = json.loads(alice.get("/api/v1/me/export").content)["entries"]
    without = next(item for item in entries if item["animeRef"]["internalId"] == other.pk)
    assert without["review"] is None
