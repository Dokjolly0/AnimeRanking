from __future__ import annotations

import json
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.test import Client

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


def test_export_requires_authentication() -> None:
    assert Client().get("/api/v1/me/export").status_code == 401


def test_export_contains_only_own_data_with_versioned_schema() -> None:
    owner = make_user("owner", superuser=True)
    alice = make_user("alice")
    bob = make_user("bob")
    assert bob.pk != alice.pk

    anime_done = create_manual_anime(
        actor=owner,
        title_display="Anime Completato",
        title_original="Kanjō Anime",
        genre_slugs=["romance"],
        episode_count=12,
    )
    anime_plan = create_manual_anime(actor=owner, title_display="Anime Da Vedere")
    anime_bob = create_manual_anime(actor=owner, title_display="Solo di Bob")

    ref = link_external_ref(
        anime=anime_done,
        provider="fake",
        external_id="fake-export-1",
        source_url="https://example.invalid/export",
    )
    record_external_rating(
        ref,
        ProviderRating(
            raw_score=85,
            raw_scale_min=0,
            raw_scale_max=100,
            vote_count=100,
            fetched_at=datetime(2026, 12, 19, 12, 0, tzinfo=UTC),
        ),
    )

    create_library_entry(
        alice,
        anime_done.pk,
        status="COMPLETED",
        progress=12,
        score=Decimal("9.5"),
        favorite=True,
        priority="HIGH",
        started_on=date(2026, 10, 1),
        completed_on=date(2026, 10, 12),
        private_note="Nota privata di Alice",
    )
    create_library_entry(alice, anime_plan.pk, status="PLANNING")
    create_library_entry(
        bob,
        anime_bob.pk,
        status="WATCHING",
        progress=3,
        private_note="Segreto di Bob",
    )
    create_library_entry(bob, anime_done.pk, status="DROPPED", private_note="Nota di Bob")

    client = logged_client("alice")
    response = client.get("/api/v1/me/export")
    assert response.status_code == 200
    assert response["Content-Type"].startswith("application/json")
    assert response["Content-Disposition"] == 'attachment; filename="animerank-export.json"'
    assert response["Cache-Control"] == "private, no-store"

    raw_text = response.content.decode("utf-8")
    assert "password" not in raw_text.lower()
    assert "session" not in raw_text.lower()
    assert "Segreto di Bob" not in raw_text
    assert "Nota di Bob" not in raw_text
    assert "Solo di Bob" not in raw_text

    payload = json.loads(raw_text)
    assert payload["schemaVersion"] == 1
    assert datetime.fromisoformat(payload["exportedAt"])
    assert payload["user"]["username"] == "alice"
    assert payload["user"]["email"] == "alice@example.com"
    assert payload["user"]["displayName"] == "alice"
    assert len(payload["entries"]) == 2

    done, plan = payload["entries"]
    assert done["title"] == "Anime Completato"
    assert done["titleOriginal"] == "Kanjō Anime"
    assert done["status"] == "COMPLETED"
    assert done["progress"] == 12
    assert done["score"] == 9.5
    assert done["startedOn"] == "2026-10-01"
    assert done["completedOn"] == "2026-10-12"
    assert done["favorite"] is True
    assert done["priority"] == "HIGH"
    assert done["privateNote"] == "Nota privata di Alice"
    assert done["animeRef"]["internalId"] == anime_done.pk
    assert done["animeRef"]["externalRefs"] == [
        {
            "provider": "fake",
            "externalId": "fake-export-1",
            "sourceUrl": "https://example.invalid/export",
        }
    ]
    assert datetime.fromisoformat(done["createdAt"])
    assert datetime.fromisoformat(done["updatedAt"])

    assert plan["title"] == "Anime Da Vedere"
    assert plan["status"] == "PLANNING"
    assert plan["progress"] == 0
    assert plan["score"] is None
    assert plan["startedOn"] is None
    assert plan["completedOn"] is None
    assert plan["favorite"] is False
    assert plan["privateNote"] == ""
    assert plan["animeRef"]["externalRefs"] == []

    # Bob non vede i dati di Alice: export vuoto con il solo proprio utente.
    bob_payload = json.loads(logged_client("bob").get("/api/v1/me/export").content)
    # Bob ha due record (anime_bob e anime_done), ma nessuno di Alice.
    assert bob_payload["user"]["username"] == "bob"
    assert {entry["title"] for entry in bob_payload["entries"]} == {
        "Solo di Bob",
        "Anime Completato",
    }
    assert all(entry["privateNote"] != "Nota privata di Alice" for entry in bob_payload["entries"])
    assert all(entry["title"] != "Anime Da Vedere" for entry in bob_payload["entries"])

    # Utente senza dati: export valido con entries vuote.
    empty_client = logged_client(make_user("empty").username)
    empty = json.loads(empty_client.get("/api/v1/me/export").content)
    assert empty["schemaVersion"] == 1
    assert empty["entries"] == []
