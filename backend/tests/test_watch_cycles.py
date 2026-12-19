"""Test v0.3: cicli di visione (rewatch), sincronizzazione, statistiche ed export/import."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal

import pytest
from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client

from apps.catalog.services import create_manual_anime
from apps.library.models import UserAnime, WatchCycle
from apps.library.services import create_library_entry, update_library_entry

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


def progress_call(client: Client, anime_id: int, key: str):
    return client.post(
        f"/api/v1/library/{anime_id}/progress",
        HTTP_X_CSRFTOKEN=csrf_token(client),
        HTTP_IDEMPOTENCY_KEY=key,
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


def test_cycles_sync_with_progress_dates_and_increment(alice, bob, owner) -> None:
    anime = create_manual_anime(
        actor=owner,
        title_display="Cicli Sync",
        episode_count=12,
        duration_minutes=24,
        start_date=date(2022, 1, 1),
    )
    user = get_user_model().objects.get(username="alice")
    entry, _ = create_library_entry(user, anime.pk, status="WATCHING", progress=0)
    assert WatchCycle.objects.filter(user_anime=entry).count() == 1

    assert Client().get(f"/api/v1/library/{anime.pk}/cycles").status_code == 401
    assert bob.get(f"/api/v1/library/{anime.pk}/cycles").status_code == 404
    assert alice.get(f"/api/v1/library/{anime.pk}/cycles").status_code == 200

    progress_call(alice, anime.pk, "11111111-1111-1111-1111-111111111111")
    body = alice.get(f"/api/v1/library/{anime.pk}/cycles").json()
    assert body["animeId"] == anime.pk
    assert body["currentCycleNumber"] == 1
    assert body["totalEpisodesWatched"] == 1
    assert body["entry"]["progress"] == 1
    assert len(body["cycles"]) == 1
    assert body["cycles"][0]["cycleNumber"] == 1
    assert body["cycles"][0]["progress"] == 1
    assert body["cycles"][0]["startedOn"] is None
    assert body["cycles"][0]["completedOn"] is None

    # Progresso manuale e date si riflettono sul ciclo corrente.
    entry = UserAnime.objects.get(user=user, anime=anime)
    update_library_entry(
        user,
        anime.pk,
        version=entry.version,
        progress=5,
        started_on=date(2026, 1, 1),
    )
    body = alice.get(f"/api/v1/library/{anime.pk}/cycles").json()
    assert body["cycles"][0]["progress"] == 5
    assert body["cycles"][0]["startedOn"] == "2026-01-01"
    assert body["totalEpisodesWatched"] == 5
    assert body["entry"]["version"] == 3

    # Completamento automatico imposta completedOn anche sul ciclo.
    entry = UserAnime.objects.get(user=user, anime=anime)
    update_library_entry(user, anime.pk, version=entry.version, status="COMPLETED", progress=12)
    body = alice.get(f"/api/v1/library/{anime.pk}/cycles").json()
    assert body["cycles"][0]["progress"] == 12
    assert body["cycles"][0]["completedOn"] is not None


def test_start_rewatch_rules_versions_history_and_stats(alice, bob, owner, monkeypatch) -> None:
    anime = create_manual_anime(
        actor=owner,
        title_display="Cicli Rewatch",
        episode_count=12,
        duration_minutes=24,
    )
    user = get_user_model().objects.get(username="alice")
    entry, _ = create_library_entry(
        user,
        anime.pk,
        status="COMPLETED",
        progress=12,
        score=Decimal("9.0"),
        started_on=date(2026, 1, 1),
        completed_on=date(2026, 1, 12),
    )
    # Rewatch vietato su anime non completato.
    other = create_manual_anime(actor=owner, title_display="Cicli Non Completo")
    other_entry, _ = create_library_entry(user, other.pk, status="WATCHING", progress=1)
    rejected = call(
        alice,
        "post",
        f"/api/v1/library/{other.pk}/cycles",
        {"version": other_entry.version},
    )
    assert rejected.status_code == 400
    assert rejected.json()["error"]["code"] == "VALIDATION_ERROR"

    # Versione obsoleta -> 409 VERSION_CONFLICT.
    stale = call(
        alice,
        "post",
        f"/api/v1/library/{anime.pk}/cycles",
        {"version": entry.version + 10},
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "VERSION_CONFLICT"
    assert stale.json()["error"]["details"]["currentVersion"] == entry.version
    assert WatchCycle.objects.filter(user_anime=entry).count() == 1

    # Nessuna modifica per Bob.
    assert (
        call(
            bob,
            "post",
            f"/api/v1/library/{anime.pk}/cycles",
            {"version": entry.version, "startedOn": "2026-02-01"},
        ).status_code
        == 404
    )

    started = call(
        alice,
        "post",
        f"/api/v1/library/{anime.pk}/cycles",
        {"version": entry.version, "startedOn": "2026-02-01"},
    )
    assert started.status_code == 200, started.content
    body = started.json()
    assert body["currentCycleNumber"] == 2
    assert body["totalEpisodesWatched"] == 12
    assert [cycle["cycleNumber"] for cycle in body["cycles"]] == [1, 2]
    assert body["cycles"][0]["progress"] == 12
    assert body["cycles"][0]["startedOn"] == "2026-01-01"
    assert body["cycles"][0]["completedOn"] == "2026-01-12"
    assert body["cycles"][1]["progress"] == 0
    assert body["cycles"][1]["startedOn"] == "2026-02-01"
    assert body["cycles"][1]["completedOn"] is None
    assert body["entry"]["status"] == "WATCHING"
    assert body["entry"]["progress"] == 0
    assert body["entry"]["startedOn"] == "2026-02-01"
    assert body["entry"]["completedOn"] is None
    assert body["entry"]["score"] == 9.0
    assert body["entry"]["version"] == 2

    # +1 aggiorna solo il ciclo corrente; lo storico resta.
    inc = progress_call(alice, anime.pk, "22222222-2222-2222-2222-222222222222")
    assert inc.status_code == 200, inc.content
    assert inc.json()["progress"] == 1
    body = alice.get(f"/api/v1/library/{anime.pk}/cycles").json()
    assert [cycle["progress"] for cycle in body["cycles"]] == [12, 1]
    assert body["totalEpisodesWatched"] == 13

    # Completamento del secondo ciclo e nuovo rewatch (ciclo 3).
    entry = UserAnime.objects.get(user=user, anime=anime)
    entry = update_library_entry(
        user, anime.pk, version=entry.version, status="COMPLETED", progress=12
    )
    body = alice.get(f"/api/v1/library/{anime.pk}/cycles").json()
    assert body["cycles"][1]["progress"] == 12
    assert body["cycles"][1]["completedOn"] is not None
    started_again = call(
        alice, "post", f"/api/v1/library/{anime.pk}/cycles", {"version": entry.version}
    )
    assert started_again.status_code == 200, started_again.content
    body = started_again.json()
    assert body["currentCycleNumber"] == 3
    assert [cycle["cycleNumber"] for cycle in body["cycles"]] == [1, 2, 3]
    assert [cycle["progress"] for cycle in body["cycles"]] == [12, 12, 0]
    assert body["totalEpisodesWatched"] == 24

    # Statistiche: episodi e tempo stimato sommano tutti i cicli tracciati
    # (incluso il record "Cicli Non Completo": 1 episodio senza durata).
    stats = alice.get("/api/v1/stats/me").json()
    assert stats["episodesWatched"] == 25
    assert stats["estimatedMinutes"] == 24 * 24

    # Export JSON include lo storico dei cicli.
    exported = alice.get("/api/v1/me/export").json()
    export_entry = next(
        row for row in exported["entries"] if row["animeRef"]["internalId"] == anime.pk
    )
    assert [cycle["cycleNumber"] for cycle in export_entry["watchCycles"]] == [1, 2, 3]
    assert [cycle["progress"] for cycle in export_entry["watchCycles"]] == [12, 12, 0]


def test_watch_cycles_export_import_roundtrip_and_validation(alice, owner) -> None:
    anime = create_manual_anime(
        actor=owner, title_display="Cicli Roundtrip", episode_count=12, duration_minutes=20
    )
    user = get_user_model().objects.get(username="alice")
    entry, _ = create_library_entry(
        user,
        anime.pk,
        status="COMPLETED",
        progress=12,
        started_on=date(2026, 1, 1),
        completed_on=date(2026, 1, 12),
    )
    call(
        alice,
        "post",
        f"/api/v1/library/{anime.pk}/cycles",
        {"version": entry.version, "startedOn": "2026-02-01"},
    )
    progress_call(alice, anime.pk, "33333333-3333-3333-3333-333333333333")
    exported = alice.get("/api/v1/me/export").json()

    # Cancella record (cascade cicli) e reimporta.
    call(alice, "delete", f"/api/v1/library/{anime.pk}")
    assert WatchCycle.objects.count() == 0

    def upload_export(payload: dict):
        uploaded = SimpleUploadedFile(
            "export.json",
            json.dumps(payload).encode(),
            content_type="application/json",
        )
        return alice.post(
            "/api/v1/imports/preview",
            data={"file": uploaded, "conflictStrategy": "keep_local"},
            HTTP_X_CSRFTOKEN=csrf_token(alice),
        )

    preview = upload_export(exported)
    assert preview.status_code == 201, preview.content
    preview_body = preview.json()
    assert preview_body["counts"]["new"] == 1
    commit = call(alice, "post", f"/api/v1/imports/{preview_body['id']}/commit", {})
    assert commit.status_code == 200, commit.content
    assert commit.json()["result"]["counts"]["created"] == 1
    restored = UserAnime.objects.get(user=user, anime=anime)
    assert restored.progress == 1 and restored.status == "WATCHING"
    cycles = list(WatchCycle.objects.filter(user_anime=restored).order_by("cycle_number"))
    assert [(cycle.cycle_number, cycle.progress) for cycle in cycles] == [(1, 12), (2, 1)]
    assert cycles[0].completed_on == date(2026, 1, 12)
    assert cycles[1].started_on == date(2026, 2, 1)
    body = alice.get(f"/api/v1/library/{anime.pk}/cycles").json()
    assert body["totalEpisodesWatched"] == 13

    # watchCycles incoerente con progress -> riga non valida.
    bad_payload = {
        "schemaVersion": 1,
        "entries": [
            {
                "title": "Cicli Roundtrip",
                "status": "WATCHING",
                "progress": 5,
                "watchCycles": [{"cycleNumber": 1, "progress": 4}],
            }
        ],
    }
    bad_preview = upload_export(bad_payload)
    assert bad_preview.status_code == 201
    assert bad_preview.json()["counts"]["invalid"] == 1
    assert any(
        "watchCycles" in error["message"] or "ciclo" in error["message"]
        for error in bad_preview.json()["errors"]
    )
