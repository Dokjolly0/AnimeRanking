from __future__ import annotations

import json
import uuid
from datetime import timedelta

import pytest
from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.test import Client
from django.utils import timezone

from apps.catalog.models import Anime
from apps.catalog.services import create_manual_anime
from apps.library.models import IdempotencyKey, UserAnime
from apps.library.services import (
    LibraryValidationError,
    increment_progress,
    score_to_tenths,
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


def call(client: Client, method: str, path: str, payload: dict | None = None, **extra):
    fn = getattr(client, method)
    return fn(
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


def test_score_conversion_boundaries() -> None:
    from decimal import Decimal

    assert score_to_tenths(Decimal("1.0")) == 10
    assert score_to_tenths(Decimal("9.5")) == 95
    assert score_to_tenths(Decimal("10.0")) == 100
    assert score_to_tenths(None) is None
    for bad in (Decimal("0.9"), Decimal("10.1"), Decimal("9.55")):
        with pytest.raises(LibraryValidationError):
            score_to_tenths(bad)


def test_put_creates_once_per_user_and_is_idempotent(alice, bob, make_anime) -> None:
    anime = make_anime("Anime Watchlist", episode_count=12, genre_slugs=["romance"])

    created = call(alice, "put", f"/api/v1/library/{anime.pk}", {})
    assert created.status_code == 201, created.content
    body = created.json()
    assert body["animeId"] == anime.pk
    assert body["status"] == "PLANNING"
    assert body["progress"] == 0
    assert body["score"] is None
    assert body["favorite"] is False
    assert body["priority"] == "NORMAL"
    assert body["startedOn"] is None
    assert body["completedOn"] is None
    assert body["privateNote"] == ""
    assert body["version"] == 1
    assert UserAnime.objects.filter(user__username="alice", anime=anime).count() == 1

    # Lettura del singolo record personale (404 se non presente per l'utente).
    assert alice.get(f"/api/v1/library/{anime.pk}").status_code == 200
    assert bob.get(f"/api/v1/library/{anime.pk}").status_code == 404
    assert Client().get(f"/api/v1/library/{anime.pk}").status_code == 401

    # Secondo PUT dello stesso utente: nessun duplicato, record invariato.
    again = call(alice, "put", f"/api/v1/library/{anime.pk}", {"status": "WATCHING"})
    assert again.status_code == 200
    assert again.json()["id"] == body["id"]
    assert again.json()["status"] == "PLANNING"
    assert UserAnime.objects.filter(user__username="alice", anime=anime).count() == 1

    # Un altro utente può avere lo stesso anime con un record indipendente.
    bob_put = call(bob, "put", f"/api/v1/library/{anime.pk}", {"status": "WATCHING"})
    assert bob_put.status_code == 201
    assert bob_put.json()["id"] != body["id"]
    assert UserAnime.objects.filter(anime=anime).count() == 2
    assert UserAnime.objects.get(pk=bob_put.json()["id"]).user.username == "bob"

    # Input non validi / risorse mancanti.
    assert call(alice, "put", "/api/v1/library/999999", {}).status_code == 404
    bad_progress = call(alice, "put", f"/api/v1/library/{make_anime('Altro').pk}", {"progress": -1})
    assert bad_progress.status_code in (400, 422)
    too_much = call(
        alice, "put", f"/api/v1/library/{make_anime('Undici', episode_count=2).pk}", {"progress": 3}
    )
    assert too_much.status_code == 400
    assert too_much.json()["error"]["code"] == "VALIDATION_ERROR"


def test_mutations_require_session_and_csrf(make_anime, alice) -> None:
    anime = make_anime("Anime CSRF")
    anonymous = Client(enforce_csrf_checks=True)
    response = anonymous.put(
        f"/api/v1/library/{anime.pk}",
        data=json.dumps({}),
        content_type="application/json",
    )
    assert response.status_code in (401, 403)

    # Sessione valida ma senza header CSRF: 403 e nessuna scrittura.
    no_csrf = alice.put(
        f"/api/v1/library/{anime.pk}",
        data=json.dumps({}),
        content_type="application/json",
    )
    assert no_csrf.status_code == 403
    assert UserAnime.objects.count() == 0

    # GET non mutante non richiede CSRF.
    assert alice.get("/api/v1/library").status_code == 200


def test_patch_updates_fields_checks_version_and_validates_score(alice, make_anime) -> None:
    anime = make_anime("Anime Votato", episode_count=12)
    created = call(alice, "put", f"/api/v1/library/{anime.pk}", {})
    assert created.status_code == 201
    assert created.json()["version"] == 1

    updated = call(
        alice,
        "patch",
        f"/api/v1/library/{anime.pk}",
        {
            "version": 1,
            "status": "WATCHING",
            "progress": 3,
            "score": 9.5,
            "favorite": True,
            "priority": "HIGH",
            "startedOn": "2026-10-01",
            "privateNote": "  bella  ",
        },
    )
    assert updated.status_code == 200, updated.content
    body = updated.json()
    assert body["status"] == "WATCHING"
    assert body["progress"] == 3
    assert body["score"] == 9.5
    assert body["favorite"] is True
    assert body["priority"] == "HIGH"
    assert body["startedOn"] == "2026-10-01"
    assert body["privateNote"] == "bella"
    assert body["version"] == 2
    entry = UserAnime.objects.get(user__username="alice", anime=anime)
    assert entry.score_tenths == 95

    # Versione obsoleta: 409, nessuna modifica.
    stale = call(alice, "patch", f"/api/v1/library/{anime.pk}", {"version": 1, "progress": 4})
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "VERSION_CONFLICT"
    assert stale.json()["error"]["details"]["currentVersion"] == 2
    entry.refresh_from_db()
    assert entry.progress == 3
    assert entry.version == 2

    # Voto come stringa con virgola.
    comma = call(alice, "patch", f"/api/v1/library/{anime.pk}", {"version": 2, "score": "8,5"})
    assert comma.status_code == 200
    assert comma.json()["score"] == 8.5
    assert comma.json()["version"] == 3

    # Voto azzerabile (null = non valutato).
    cleared = call(alice, "patch", f"/api/v1/library/{anime.pk}", {"version": 3, "score": None})
    assert cleared.status_code == 200
    assert cleared.json()["score"] is None
    assert cleared.json()["version"] == 4

    # Voti fuori scala / precisione eccessiva / non numerici.
    current_version = 4
    for bad_score in (11, 0, 9.55, "abc", True, "NaN"):
        bad = call(
            alice,
            "patch",
            f"/api/v1/library/{anime.pk}",
            {"version": current_version, "score": bad_score},
        )
        assert bad.status_code in (400, 422), bad_score
    entry.refresh_from_db()
    assert entry.score_tenths is None
    assert entry.version == 4

    # Progresso oltre il totale noto (12): 400.
    over = call(alice, "patch", f"/api/v1/library/{anime.pk}", {"version": 4, "progress": 13})
    assert over.status_code == 400
    assert over.json()["error"]["code"] == "VALIDATION_ERROR"
    entry.refresh_from_db()
    assert entry.progress == 3
    assert entry.version == 4

    # Campi non nullable esplicitamente null.
    null_status = call(
        alice, "patch", f"/api/v1/library/{anime.pk}", {"version": 4, "status": None}
    )
    assert null_status.status_code == 400

    # Record inesistente.
    missing = call(
        alice, "patch", f"/api/v1/library/{make_anime('Mai aggiunto').pk}", {"version": 1}
    )
    assert missing.status_code == 404


def test_completed_status_sets_date_and_dates_are_validated(alice, make_anime) -> None:
    unknown_total = make_anime("Anime Lungo", episode_count=None)
    created = call(
        alice,
        "put",
        f"/api/v1/library/{unknown_total.pk}",
        {"status": "WATCHING", "progress": 7, "startedOn": "2026-12-01"},
    )
    assert created.status_code == 201
    assert created.json()["progress"] == 7  # 7/? valido, nessun completamento implicito

    completed = call(
        alice,
        "patch",
        f"/api/v1/library/{unknown_total.pk}",
        {"version": 1, "status": "COMPLETED"},
    )
    assert completed.status_code == 200
    assert completed.json()["status"] == "COMPLETED"
    assert completed.json()["completedOn"] == timezone.localdate().isoformat()
    assert completed.json()["progress"] == 7

    # Data di fine precedente alla data di inizio: rifiutata senza modifiche.
    dated = make_anime("Anime Datato", episode_count=12)
    call(
        alice,
        "put",
        f"/api/v1/library/{dated.pk}",
        {"startedOn": "2026-12-10"},
    )
    bad = call(
        alice,
        "patch",
        f"/api/v1/library/{dated.pk}",
        {"version": 1, "completedOn": "2026-12-01", "status": "COMPLETED"},
    )
    assert bad.status_code == 400
    entry = UserAnime.objects.get(user__username="alice", anime=dated)
    assert entry.version == 1
    assert entry.completed_on is None
    assert entry.status == UserAnime.Status.PLANNING


def test_progress_increment_is_atomic_idempotent_and_enforces_limit(alice, make_anime) -> None:
    anime = make_anime("Anime Due Episodi", episode_count=2)
    other = make_anime("Altro Anime", episode_count=5)
    assert call(alice, "put", f"/api/v1/library/{anime.pk}", {}).status_code == 201

    key1 = str(uuid.uuid4())
    first = call(
        alice,
        "post",
        f"/api/v1/library/{anime.pk}/progress",
        {},
        HTTP_IDEMPOTENCY_KEY=key1,
    )
    assert first.status_code == 200, first.content
    first_body = first.json()
    assert first_body["progress"] == 1
    assert first_body["version"] == 2
    assert IdempotencyKey.objects.filter(user__username="alice", action_key=key1).count() == 1
    assert (
        IdempotencyKey.objects.get(user__username="alice", action_key=key1).response_status == 200
    )

    # Retry con la stessa chiave: stessa risposta, nessun doppio conteggio.
    retry = call(
        alice,
        "post",
        f"/api/v1/library/{anime.pk}/progress",
        {},
        HTTP_IDEMPOTENCY_KEY=key1,
    )
    assert retry.status_code == 200
    assert retry.json() == first_body
    entry = UserAnime.objects.get(user__username="alice", anime=anime)
    assert entry.progress == 1
    assert entry.version == 2

    # Nuova azione, nuova chiave: secondo episodio.
    key2 = str(uuid.uuid4())
    second = call(
        alice,
        "post",
        f"/api/v1/library/{anime.pk}/progress",
        {},
        HTTP_IDEMPOTENCY_KEY=key2,
    )
    assert second.status_code == 200
    assert second.json()["progress"] == 2
    assert second.json()["version"] == 3
    assert IdempotencyKey.objects.filter(user__username="alice").count() == 2

    # Totale noto raggiunto: non si supera.
    key3 = str(uuid.uuid4())
    over = call(
        alice,
        "post",
        f"/api/v1/library/{anime.pk}/progress",
        {},
        HTTP_IDEMPOTENCY_KEY=key3,
    )
    assert over.status_code == 409
    assert over.json()["error"]["code"] == "PROGRESS_LIMIT_REACHED"
    entry.refresh_from_db()
    assert entry.progress == 2
    assert entry.version == 3
    assert not IdempotencyKey.objects.filter(user__username="alice", action_key=key3).exists()

    # Stessa chiave riusata su un altro anime → 409 IDEMPOTENCY_KEY_REUSED.
    assert call(alice, "put", f"/api/v1/library/{other.pk}", {}).status_code == 201
    reused = call(
        alice,
        "post",
        f"/api/v1/library/{other.pk}/progress",
        {},
        HTTP_IDEMPOTENCY_KEY=key1,
    )
    assert reused.status_code == 409
    assert reused.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED"
    assert UserAnime.objects.get(user__username="alice", anime=other).progress == 0

    # Header mancante o non UUID.
    missing_header = call(alice, "post", f"/api/v1/library/{anime.pk}/progress", {})
    assert missing_header.status_code == 400
    assert missing_header.json()["error"]["code"] == "VALIDATION_ERROR"
    bad_key = call(
        alice,
        "post",
        f"/api/v1/library/{anime.pk}/progress",
        {},
        HTTP_IDEMPOTENCY_KEY="not-a-uuid",
    )
    assert bad_key.status_code == 400

    # Anime non presente nella libreria dell'utente: 404.
    not_in_library = call(
        alice,
        "post",
        f"/api/v1/library/{make_anime('Non in libreria').pk}/progress",
        {},
        HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
    )
    assert not_in_library.status_code == 404


def test_increment_progress_service_replay_without_http(alice, make_anime) -> None:
    anime = make_anime("Anime Senza Totale", episode_count=None)
    call(alice, "put", f"/api/v1/library/{anime.pk}", {})
    user = get_user_model().objects.get(username="alice")
    key = str(uuid.uuid4())
    snapshot = increment_progress(user, anime.pk, idempotency_key=key)
    assert snapshot["progress"] == 1
    assert increment_progress(user, anime.pk, idempotency_key=key) == snapshot
    assert UserAnime.objects.get(user=user, anime=anime).progress == 1
    with pytest.raises(LibraryValidationError):
        increment_progress(user, anime.pk, idempotency_key="")
    # Secondo episodio con totale sconosciuto: sempre permesso.
    snapshot2 = increment_progress(user, anime.pk, idempotency_key=str(uuid.uuid4()))
    assert snapshot2["progress"] == 2


def test_delete_library_entry(alice, bob, make_anime) -> None:
    anime = make_anime("Anime Da Rimuovere")
    assert call(alice, "put", f"/api/v1/library/{anime.pk}", {}).status_code == 201
    assert call(bob, "put", f"/api/v1/library/{anime.pk}", {}).status_code == 201

    deleted = alice.delete(f"/api/v1/library/{anime.pk}", HTTP_X_CSRFTOKEN=csrf_token(alice))
    assert deleted.status_code == 204
    assert not UserAnime.objects.filter(user__username="alice", anime=anime).exists()
    assert UserAnime.objects.filter(user__username="bob", anime=anime).exists()

    again = alice.delete(f"/api/v1/library/{anime.pk}", HTTP_X_CSRFTOKEN=csrf_token(alice))
    assert again.status_code == 404


def test_library_list_isolation_filters_and_signed_cursor(alice, bob, make_anime) -> None:
    anime1 = make_anime("Anime Uno", genre_slugs=["romance"], episode_count=12)
    anime2 = make_anime("Anime Due", genre_slugs=["comedy"], episode_count=24)
    anime3 = make_anime("Anime Tre")

    assert (
        call(alice, "put", f"/api/v1/library/{anime1.pk}", {"status": "PLANNING"}).status_code
        == 201
    )
    assert (
        call(
            alice,
            "put",
            f"/api/v1/library/{anime2.pk}",
            {"status": "WATCHING", "progress": 2, "favorite": True},
        ).status_code
        == 201
    )
    assert (
        call(alice, "put", f"/api/v1/library/{anime3.pk}", {"status": "COMPLETED"}).status_code
        == 201
    )
    assert (
        call(bob, "put", f"/api/v1/library/{anime1.pk}", {"status": "WATCHING"}).status_code == 201
    )

    # updated_at deterministici: anime1 più recente, poi anime2, poi anime3.
    base = timezone.now()
    UserAnime.objects.filter(user__username="alice", anime=anime1).update(
        updated_at=base - timedelta(minutes=1)
    )
    UserAnime.objects.filter(user__username="alice", anime=anime2).update(
        updated_at=base - timedelta(minutes=2)
    )
    UserAnime.objects.filter(user__username="alice", anime=anime3).update(
        updated_at=base - timedelta(minutes=3)
    )

    assert Client().get("/api/v1/library").status_code == 401

    page1 = alice.get("/api/v1/library?limit=2")
    assert page1.status_code == 200, page1.content
    data1 = page1.json()
    assert data1["total"] == 3
    assert [item["anime"]["titleDisplay"] for item in data1["items"]] == [
        "Anime Uno",
        "Anime Due",
    ]
    assert data1["items"][0]["anime"]["genres"][0]["slug"] == "romance"
    assert data1["items"][1]["score"] is None
    assert isinstance(data1["items"][1]["anime"], dict)
    assert data1["nextCursor"]
    # Nessun dato di bob nella lista di alice.
    assert all(
        item["anime"]["id"] != anime1.pk or item["status"] == "PLANNING" for item in data1["items"]
    )

    page2 = alice.get(f"/api/v1/library?limit=2&cursor={data1['nextCursor']}")
    assert page2.status_code == 200
    data2 = page2.json()
    assert [item["anime"]["titleDisplay"] for item in data2["items"]] == ["Anime Tre"]
    assert data2["nextCursor"] is None
    all_ids = [item["id"] for item in data1["items"] + data2["items"]]
    assert len(set(all_ids)) == 3

    # Filtri.
    watching = alice.get("/api/v1/library?status=WATCHING")
    assert watching.status_code == 200
    assert watching.json()["total"] == 1
    assert watching.json()["items"][0]["anime"]["titleDisplay"] == "Anime Due"
    favorites = alice.get("/api/v1/library?favorite=true")
    assert favorites.json()["total"] == 1
    assert favorites.json()["items"][0]["anime"]["titleDisplay"] == "Anime Due"

    # Cursore manomesso → 400 INVALID_CURSOR.
    cursor = data1["nextCursor"]
    tampered = cursor[:-1] + ("A" if cursor[-1] != "A" else "B")
    bad = alice.get(f"/api/v1/library?limit=2&cursor={tampered}")
    assert bad.status_code == 400
    assert bad.json()["error"]["code"] == "INVALID_CURSOR"

    # Cursore valido ma con filtro diverso → 400 INVALID_CURSOR.
    mismatched = alice.get(f"/api/v1/library?status=WATCHING&limit=2&cursor={cursor}")
    assert mismatched.status_code == 400
    assert mismatched.json()["error"]["code"] == "INVALID_CURSOR"
