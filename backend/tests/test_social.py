"""Test v0.4: privacy, amicizie, blocchi e profilo condiviso autorizzato."""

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
from apps.library.services import create_library_entry, update_library_entry
from apps.ops.models import AuditLog
from apps.social.models import Friendship, PrivacySetting, UserBlock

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
def carol():
    make_user("carol")
    return logged_client("carol")


@pytest.fixture
def alice_user():
    return get_user_model().objects.get(username="alice")


@pytest.fixture
def bob_user():
    return get_user_model().objects.get(username="bob")


def test_privacy_defaults_partial_update_validation_and_isolation(alice, bob) -> None:
    assert Client().get("/api/v1/me/privacy").status_code == 401
    body = alice.get("/api/v1/me/privacy").json()
    assert body["profileVisibility"] == "PRIVATE"
    assert body["ratingsVisibility"] == "PRIVATE"
    assert body["listsVisibility"] == "PRIVATE"
    assert body["watchlistVisibility"] == "PRIVATE"
    assert body["statsVisibility"] == "PRIVATE"
    assert body["reviewsVisibility"] == "PRIVATE"
    assert body["rankingsVisibility"] == "PRIVATE"
    assert body["profileSearchable"] is False
    assert body["aggregateContribution"] is False
    assert body["updatedAt"]
    assert PrivacySetting.objects.filter(user__username="alice").count() == 1

    updated = call(
        alice,
        "patch",
        "/api/v1/me/privacy",
        {
            "profileVisibility": "FRIENDS",
            "ratingsVisibility": "PUBLIC",
            "profileSearchable": True,
        },
    )
    assert updated.status_code == 200, updated.content
    body = updated.json()
    assert body["profileVisibility"] == "FRIENDS"
    assert body["ratingsVisibility"] == "PUBLIC"
    assert body["profileSearchable"] is True
    assert body["listsVisibility"] == "PRIVATE"
    assert body["aggregateContribution"] is False

    # Le modifiche di Alice non toccano Bob.
    bob_body = bob.get("/api/v1/me/privacy").json()
    assert bob_body["profileVisibility"] == "PRIVATE"
    assert bob_body["profileSearchable"] is False
    assert PrivacySetting.objects.get(user__username="alice").profile_visibility == "FRIENDS"

    for bad in (
        {"profileVisibility": "AMICI"},
        {"profileVisibility": None},
        {"profileSearchable": "si"},
        {"profileSearchable": None},
        {"chiaveIgnota": "PUBLIC"},
        {"profileVisibility": "PUBLIC", "extra": 1},
    ):
        response = call(alice, "patch", "/api/v1/me/privacy", bad)
        assert response.status_code in (400, 422), (bad, response.content)
    assert alice.get("/api/v1/me/privacy").json()["profileVisibility"] == "FRIENDS"

    # Senza CSRF nessuna modifica.
    no_csrf = Client(enforce_csrf_checks=True)
    no_csrf.force_login(get_user_model().objects.get(username="alice"))
    rejected = no_csrf.patch(
        "/api/v1/me/privacy",
        data=json.dumps({"profileVisibility": "PUBLIC"}),
        content_type="application/json",
    )
    assert rejected.status_code == 403
    assert alice.get("/api/v1/me/privacy").json()["profileVisibility"] == "FRIENDS"


def test_profile_search_requires_opt_in_and_excludes_blocks(alice, bob, carol) -> None:
    assert Client().get("/api/v1/users/search?q=al").status_code == 401
    # Default: non ricercabile.
    assert alice.get("/api/v1/users/search?q=bob").json() == {"items": []}
    call(
        bob,
        "patch",
        "/api/v1/me/privacy",
        {"profileSearchable": True, "profileVisibility": "FRIENDS"},
    )
    call(
        carol,
        "patch",
        "/api/v1/me/privacy",
        {"profileSearchable": True, "profileVisibility": "PUBLIC"},
    )
    results = alice.get("/api/v1/users/search?q=bo").json()["items"]
    assert results == [
        {"username": "bob", "displayName": "bob", "avatarUrl": None},
    ]
    # Query troppo corta, limit, ricerca per display name.
    assert alice.get("/api/v1/users/search?q=b").json() == {"items": []}
    assert len(alice.get("/api/v1/users/search?q=").json()["items"]) == 0
    bob_user = get_user_model().objects.get(username="bob")
    bob_user.display_name = "Bob Rossi"
    bob_user.save(update_fields=["display_name"])
    assert [u["username"] for u in alice.get("/api/v1/users/search?q=rossi").json()["items"]] == [
        "bob"
    ]
    assert alice.get("/api/v1/users/search?q=o&limit=1").json()["items"] == []
    # Alice non compare (non searchable); Bob non trova se stesso.
    a_items = alice.get("/api/v1/users/search?q=a").json()["items"]
    assert all(item["username"] != "alice" for item in a_items)
    assert bob.get("/api/v1/users/search?q=bob").json()["items"] == []
    limited = alice.get("/api/v1/users/search?q=bob&limit=1").json()["items"]
    assert [item["username"] for item in limited] == ["bob"]

    # Dopo il blocco reciproco nessuno dei due compare nelle ricerche dell'altro.
    assert call(alice, "post", "/api/v1/blocks", {"username": "carol"}).status_code == 201
    assert carol.get("/api/v1/users/search?q=ali").json()["items"] == []
    assert alice.get("/api/v1/users/search?q=car").json()["items"] == []
    # Dopo un blocco non è possibile inviare richiesta (404 neutro).
    blocked_request = call(carol, "post", "/api/v1/friends/requests", {"username": "alice"})
    assert blocked_request.status_code == 404
    assert blocked_request.json()["error"]["code"] == "NOT_FOUND"


def test_friend_requests_lifecycle_validation_and_isolation(
    alice, bob, carol, alice_user, bob_user
) -> None:
    # 401/404/400 di base.
    anon = Client()
    assert (
        anon.post(
            "/api/v1/friends/requests",
            data=json.dumps({"username": "bob"}),
            content_type="application/json",
        ).status_code
        == 401
    )
    missing = call(alice, "post", "/api/v1/friends/requests", {"username": "nessuno"})
    assert missing.status_code == 404
    self_req = call(alice, "post", "/api/v1/friends/requests", {"username": "ALICE"})
    assert self_req.status_code == 400
    assert self_req.json()["error"]["code"] == "VALIDATION_ERROR"

    sent = call(alice, "post", "/api/v1/friends/requests", {"username": "BOB"})
    assert sent.status_code == 201, sent.content
    body = sent.json()
    request_id = body["id"]
    assert body["status"] == "PENDING"
    assert body["user"]["username"] == "bob"
    friendship = Friendship.objects.get(pk=request_id)
    assert (friendship.user_low_id, friendship.user_high_id) == (
        min(alice_user.pk, bob_user.pk),
        max(alice_user.pk, bob_user.pk),
    )
    assert friendship.requested_by_id == alice_user.pk
    assert AuditLog.objects.filter(action="FRIEND_REQUEST_SENT", target_id=str(request_id)).exists()

    # Duplicati e richieste opposte vietate.
    assert call(alice, "post", "/api/v1/friends/requests", {"username": "bob"}).status_code == 400
    opposite = call(bob, "post", "/api/v1/friends/requests", {"username": "alice"})
    assert opposite.status_code == 400
    assert opposite.json()["error"]["code"] == "VALIDATION_ERROR"

    # Liste richieste: Alice vede outgoing, Bob incoming; Carol non vede nulla.
    alice_requests = alice.get("/api/v1/friends/requests").json()
    assert alice_requests["incoming"] == []
    assert [row["id"] for row in alice_requests["outgoing"]] == [request_id]
    assert alice_requests["outgoing"][0]["user"]["username"] == "bob"
    bob_requests = bob.get("/api/v1/friends/requests").json()
    assert bob_requests["outgoing"] == []
    assert [row["id"] for row in bob_requests["incoming"]] == [request_id]
    assert bob_requests["incoming"][0]["user"]["username"] == "alice"
    assert carol.get("/api/v1/friends/requests").json() == {"incoming": [], "outgoing": []}

    # Accettazione: solo il destinatario; il richiedente e terzi ricevono 404.
    path_accept = f"/api/v1/friends/requests/{request_id}/accept"
    assert call(alice, "post", path_accept, {}).status_code == 404
    assert call(carol, "post", path_accept, {}).status_code == 404
    accepted = call(bob, "post", path_accept, {})
    assert accepted.status_code == 200, accepted.content
    assert accepted.json() == {"incoming": [], "outgoing": []}
    friendship.refresh_from_db()
    assert friendship.status == "ACCEPTED" and friendship.accepted_at is not None
    accepted_log = AuditLog.objects.filter(
        action="FRIEND_REQUEST_ACCEPTED", target_id=str(request_id)
    )
    assert accepted_log.exists()

    # Lista amici reciproca; nessun dato sensibile extra.
    alice_friends = alice.get("/api/v1/friends").json()
    bob_friends = bob.get("/api/v1/friends").json()
    assert [row["user"]["username"] for row in alice_friends] == ["bob"]
    assert [row["user"]["username"] for row in bob_friends] == ["alice"]
    assert alice_friends[0]["friendshipId"] == request_id
    assert set(alice_friends[0]["user"]) == {"username", "displayName", "avatarUrl"}
    assert carol.get("/api/v1/friends").json() == []

    # Terzi non possono rimuovere l'amicizia.
    assert call(carol, "delete", f"/api/v1/friends/{request_id}").status_code == 404
    assert Friendship.objects.filter(pk=request_id).exists()
    removed = call(bob, "delete", f"/api/v1/friends/{request_id}")
    assert removed.status_code == 204
    assert not Friendship.objects.filter(pk=request_id).exists()
    assert alice.get("/api/v1/friends").json() == []
    assert AuditLog.objects.filter(action="FRIEND_REMOVED", target_id=str(request_id)).exists()

    # Nuova richiesta, rifiuto del destinatario, poi annullamento del richiedente.
    second = call(carol, "post", "/api/v1/friends/requests", {"username": "alice"}).json()
    reject_path = f"/api/v1/friends/requests/{second['id']}"
    assert call(alice, "post", f"{reject_path}/reject", {}).status_code == 204
    assert not Friendship.objects.filter(pk=second["id"]).exists()
    assert call(carol, "post", f"{reject_path}/accept", {}).status_code == 404
    third = call(alice, "post", "/api/v1/friends/requests", {"username": "carol"}).json()
    assert call(alice, "delete", f"/api/v1/friends/{third['id']}").status_code == 204
    assert not Friendship.objects.filter(pk=third["id"]).exists()


def test_blocks_revoke_friendship_and_prevent_requests_until_unblock(
    alice, bob, bob_user
) -> None:
    assert call(alice, "post", "/api/v1/blocks", {"username": "alice"}).status_code == 400
    assert call(alice, "post", "/api/v1/blocks", {"username": "nessuno"}).status_code == 404
    req = call(alice, "post", "/api/v1/friends/requests", {"username": "bob"}).json()
    call(bob, "post", f"/api/v1/friends/requests/{req['id']}/accept", {})
    assert Friendship.objects.count() == 1

    blocked = call(alice, "post", "/api/v1/blocks", {"username": "BOB"})
    assert blocked.status_code == 201, blocked.content
    assert blocked.json()["user"]["username"] == "bob"
    assert UserBlock.objects.filter(blocker__username="alice", blocked__username="bob").exists()
    # Il blocco revoca subito l'amicizia.
    assert Friendship.objects.count() == 0
    assert alice.get("/api/v1/friends").json() == []
    assert bob.get("/api/v1/friends").json() == []
    # Idempotente.
    assert call(alice, "post", "/api/v1/blocks", {"username": "bob"}).status_code == 201
    assert UserBlock.objects.count() == 1
    blocks = alice.get("/api/v1/blocks").json()
    assert [row["user"]["username"] for row in blocks] == ["bob"]
    assert bob.get("/api/v1/blocks").json() == []

    # In entrambe le direzioni non si inviano richieste né si accetta nulla.
    for client, target in ((bob, "alice"), (alice, "bob")):
        res = call(client, "post", "/api/v1/friends/requests", {"username": target})
        assert res.status_code == 404
        assert res.json()["error"]["message"] == "Utente non trovato."
    # Un blocco pendente (creato prima) viene eliminato.
    make_user("carol")
    carol_client = logged_client("carol")
    pending = call(carol_client, "post", "/api/v1/friends/requests", {"username": "alice"}).json()
    call(alice, "post", "/api/v1/blocks", {"username": "carol"})
    assert not Friendship.objects.filter(pk=pending["id"]).exists()
    accept_pending = call(
        carol_client, "post", f"/api/v1/friends/requests/{pending['id']}/accept", {}
    )
    assert accept_pending.status_code == 404

    # Unblock: rimuove il blocco ma l'amicizia revocata non torna.
    assert call(bob, "delete", "/api/v1/blocks/alice").status_code == 404
    assert call(alice, "delete", "/api/v1/blocks/nessuno").status_code == 404
    assert call(alice, "delete", "/api/v1/blocks/bob").status_code == 204
    assert not UserBlock.objects.filter(blocker__username="alice", blocked__username="bob").exists()
    # Resta il blocco verso Carol (non sbloccato).
    assert UserBlock.objects.filter(blocker__username="alice", blocked__username="carol").exists()
    assert call(alice, "delete", "/api/v1/blocks/bob").status_code == 404
    assert call(bob, "post", "/api/v1/friends/requests", {"username": "alice"}).status_code == 201
    # Il secondo blocco idempotente non scrive un audit duplicato.
    assert AuditLog.objects.filter(action="USER_BLOCKED", target_id=str(bob_user.pk)).count() == 1
    assert AuditLog.objects.filter(action="USER_UNBLOCKED", target_id=str(bob_user.pk)).count() == 1


def test_profile_visibility_matrix_isolation_and_no_private_leaks(
    alice, bob, carol, owner, alice_user
) -> None:
    anime = create_manual_anime(
        actor=owner,
        title_display="Profilo Anime",
        title_original="Purofiru",
        format="TV",
        start_date=date(2022, 1, 1),
        episode_count=12,
        duration_minutes=24,
        genre_slugs=["romance"],
    )
    ref = link_external_ref(anime=anime, provider="fake", external_id="profile-ext-1")
    record_external_rating(
        ref,
        ProviderRating(
            raw_score=Decimal("85"),
            raw_scale_min=Decimal("0"),
            raw_scale_max=Decimal("100"),
            vote_count=500,
            popularity=Decimal("1000"),
            fetched_at=FETCHED_AT,
        ),
    )
    entry, _ = create_library_entry(
        alice_user,
        anime.pk,
        status="COMPLETED",
        progress=12,
        score=Decimal("9.5"),
        favorite=True,
        started_on=date(2026, 1, 1),
        completed_on=date(2026, 1, 12),
        private_note="NOTA PRIVATA SEGRETA",
    )
    update_library_entry(alice_user, anime.pk, version=entry.version, score=Decimal("9.5"))
    watched = create_manual_anime(
        actor=owner, title_display="Profilo Watch", start_date=date(2023, 1, 1)
    )
    create_library_entry(alice_user, watched.pk, status="PLANNING", priority="HIGH")
    call(
        alice,
        "put",
        f"/api/v1/library/{anime.pk}/secondary-ratings",
        {"scores": {"plot": 8.5}},
    )
    call(
        alice,
        "put",
        f"/api/v1/library/{anime.pk}/review",
        {"body": "Recensione FRIENDS di Alice", "spoiler": True, "visibility": "FRIENDS"},
    )
    call(
        alice,
        "put",
        f"/api/v1/library/{watched.pk}/review",
        {"body": "Recensione PRIVATA di Alice", "visibility": "PRIVATE"},
    )
    manual = call(
        alice,
        "post",
        "/api/v1/collections",
        {"name": "Collezione FRIENDS", "kind": "MANUAL", "visibility": "FRIENDS"},
    ).json()
    call(
        alice,
        "post",
        f"/api/v1/collections/{manual['id']}/items",
        {"version": manual["version"], "animeId": anime.pk},
    )
    private_coll = call(
        alice,
        "post",
        "/api/v1/collections",
        {"name": "Collezione PRIVATA", "kind": "MANUAL", "visibility": "PRIVATE"},
    ).json()
    call(
        alice,
        "post",
        f"/api/v1/collections/{private_coll['id']}/items",
        {"version": private_coll["version"], "animeId": anime.pk},
    )
    call(
        alice,
        "post",
        "/api/v1/collections",
        {
            "name": "Dinamica FRIENDS",
            "kind": "DYNAMIC",
            "visibility": "FRIENDS",
            "filterConfig": {"source": "personal", "genres": ["romance"]},
        },
    ).json()

    # Anonimo: 401; profilo default PRIVATE: 404 neutro per gli altri.
    assert Client().get("/api/v1/users/alice").status_code == 401
    for client in (bob, carol):
        res = client.get("/api/v1/users/alice")
        assert res.status_code == 404
        assert res.json()["error"]["code"] == "NOT_FOUND"
    assert bob.get("/api/v1/users/inesistente").status_code == 404

    # Il proprietario vede sempre tutto il proprio profilo.
    own = alice.get("/api/v1/users/alice")
    assert own.status_code == 200
    own_body = own.json()
    assert own_body["isSelf"] is True and own_body["relation"] == "SELF"
    assert own_body["ratings"][0]["score"] == 9.5
    assert len(own_body["reviews"]) == 2
    assert [c["name"] for c in own_body["collections"]] == [
        "Dinamica FRIENDS",
        "Collezione PRIVATA",
        "Collezione FRIENDS",
    ] or {c["name"] for c in own_body["collections"]} == {
        "Dinamica FRIENDS",
        "Collezione PRIVATA",
        "Collezione FRIENDS",
    }

    # Profilo FRIENDS: estraneo 404; amico vede solo le sezioni impostate FRIENDS/PUBLIC.
    call(
        alice,
        "patch",
        "/api/v1/me/privacy",
        {
            "profileVisibility": "FRIENDS",
            "ratingsVisibility": "FRIENDS",
            "listsVisibility": "FRIENDS",
            "watchlistVisibility": "PUBLIC",
            "statsVisibility": "FRIENDS",
            "reviewsVisibility": "FRIENDS",
            "rankingsVisibility": "FRIENDS",
        },
    )
    assert bob.get("/api/v1/users/alice").status_code == 404
    request = call(bob, "post", "/api/v1/friends/requests", {"username": "alice"}).json()
    # Richiesta pendente non conferisce accesso.
    assert bob.get("/api/v1/users/alice").status_code == 404
    call(alice, "post", f"/api/v1/friends/requests/{request['id']}/accept", {})
    profile = bob.get("/api/v1/users/alice")
    assert profile.status_code == 200, profile.content
    body = profile.json()
    assert body["username"] == "alice"
    assert body["isSelf"] is False
    assert body["relation"] == "FRIENDS"
    assert body["friendshipId"] == request["id"]
    assert "email" not in body and "alice@example.com" not in profile.content.decode()
    assert "NOTA PRIVATA SEGRETA" not in profile.content.decode()
    assert "notaPrivata" not in profile.content.decode()

    # Ratings: voto, senza note/stato; ordinati per voto.
    assert body["ratings"] == [
        {
            "animeId": anime.pk,
            "title": "Profilo Anime",
            "titleOriginal": "Purofiru",
            "score": 9.5,
        }
    ]
    # Lists: solo non-PLANNING, senza voti/note; watchlist separata.
    assert [row["animeId"] for row in body["lists"]] == [anime.pk]
    assert body["lists"][0]["status"] == "COMPLETED"
    assert body["lists"][0]["progress"] == 12
    assert "score" not in body["lists"][0] and "privateNote" not in body["lists"][0]
    assert [row["animeId"] for row in body["watchlist"]] == [watched.pk]
    assert body["watchlist"][0]["priority"] == "HIGH"

    # Stats aggregate senza timezone né dati di altri.
    stats = body["stats"]
    assert stats["counts"]["completed"] == 1
    assert stats["counts"]["total"] == 2
    assert stats["episodesWatched"] == 12
    assert stats["averageScore"] == 9.5
    assert stats["communityComparison"]["comparedCount"] == 1
    assert "timezone" not in stats

    # Reviews: solo quella FRIENDS visibile; la PRIVATA è assente; spoiler segnalato.
    assert body["reviews"] == [
        {
            "id": body["reviews"][0]["id"],
            "animeId": anime.pk,
            "title": "Profilo Anime",
            "body": "Recensione FRIENDS di Alice",
            "spoiler": True,
            "updatedAt": body["reviews"][0]["updatedAt"],
        }
    ]
    assert isinstance(body["reviews"][0]["id"], int)
    assert "Recensione PRIVATA di Alice" not in profile.content.decode()

    # Collezioni: solo quelle FRIENDS, con elementi manuali e risultati dinamici.
    assert [c["name"] for c in body["collections"]] == ["Dinamica FRIENDS", "Collezione FRIENDS"]
    by_name = {c["name"]: c for c in body["collections"]}
    assert by_name["Collezione FRIENDS"]["kind"] == "MANUAL"
    assert [item["title"] for item in by_name["Collezione FRIENDS"]["items"]] == ["Profilo Anime"]
    assert by_name["Dinamica FRIENDS"]["scope"] == "my-rated-anime"
    assert [item["title"] for item in by_name["Dinamica FRIENDS"]["items"]] == ["Profilo Anime"]
    assert "Collezione PRIVATA" not in profile.content.decode()

    # Estraneo Carol: profilo ancora 404; se profilo PUBLIC vede solo sezioni PUBLIC.
    call(
        alice,
        "patch",
        "/api/v1/me/privacy",
        {
            "profileVisibility": "PUBLIC",
            "ratingsVisibility": "PRIVATE",
            "listsVisibility": "PRIVATE",
            "watchlistVisibility": "PUBLIC",
            "statsVisibility": "PRIVATE",
            "reviewsVisibility": "PRIVATE",
            "rankingsVisibility": "PRIVATE",
        },
    )
    carol_profile = carol.get("/api/v1/users/alice")
    assert carol_profile.status_code == 200, carol_profile.content
    carol_body = carol_profile.json()
    assert carol_body["relation"] == "NONE"
    assert carol_body["ratings"] is None
    assert carol_body["lists"] is None
    assert carol_body["stats"] is None
    assert carol_body["reviews"] is None
    assert carol_body["collections"] is None
    assert [row["animeId"] for row in carol_body["watchlist"]] == [watched.pk]
    assert "NOTA PRIVATA SEGRETA" not in carol_profile.content.decode()
    assert "Recensione" not in carol_profile.content.decode()

    # Il blocco revoca immediatamente la visibilità anche all'amico.
    assert call(alice, "post", "/api/v1/blocks", {"username": "bob"}).status_code == 201
    assert bob.get("/api/v1/users/alice").status_code == 404
    assert alice.get("/api/v1/users/bob").status_code == 404
    # Sblocco: non essendoci più amicizia, tornano valide le regole PUBLIC.
    assert call(alice, "delete", "/api/v1/blocks/bob").status_code == 204
    assert bob.get("/api/v1/users/alice").status_code == 200
    assert bob.get("/api/v1/users/alice").json()["relation"] == "NONE"
    assert bob.get("/api/v1/users/alice").json()["ratings"] is None
    # Utente sospeso/non attivo: profilo 404 neutro.
    bob_user = get_user_model().objects.get(username="bob")
    bob_user.is_active = False
    bob_user.save(update_fields=["is_active"])
    assert alice.get("/api/v1/users/bob").status_code == 404
