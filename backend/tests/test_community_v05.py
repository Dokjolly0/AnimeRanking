"""Test v0.5: ranking amici/community con consenso e soglia, confronto e segnalazioni."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import Client

from apps.catalog.models import Anime
from apps.catalog.services import (
    create_manual_anime,
)
from apps.library.models import UserAnime
from apps.library.services import create_library_entry, update_library_entry
from apps.ops.models import AuditLog
from apps.ops.services import update_app_settings
from apps.ratings.models import Review
from apps.social.reports import (
    ReportPermissionError,
    ReportValidationError,
    moderate_report,
)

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


def _add_friend(client_a: Client, user_a, client_b: Client, username_b: str) -> None:
    req = call(client_a, "post", "/api/v1/friends/requests", {"username": username_b})
    assert req.status_code == 201, req.content
    accepted = call(client_b, "post", f"/api/v1/friends/requests/{req.json()['id']}/accept", {})
    assert accepted.status_code == 200, accepted.content


def _rate(user, anime: Anime, score: str) -> UserAnime:
    entry, _ = create_library_entry(user, anime.pk)
    return update_library_entry(user, anime.pk, version=entry.version, score=Decimal(score))


def _set_privacy(client: Client, **updates) -> None:
    response = call(client, "patch", "/api/v1/me/privacy", updates)
    assert response.status_code == 200, response.content


def test_friends_ranking_visibility_averaging_tiebreak_filters_and_cursor(owner) -> None:
    alice = make_user("alice")
    bob = make_user("bob")
    carol = make_user("carol")
    dave = make_user("dave")
    erin = make_user("erin")
    clients = {name: logged_client(name) for name in ("alice", "bob", "carol", "dave", "erin")}


    # Amicizie: Alice-Bob, Alice-Carol, Alice-Dave; Erin è richiesta pendente.
    _add_friend(clients["alice"], alice, clients["bob"], "bob")
    _add_friend(clients["alice"], alice, clients["carol"], "carol")
    _add_friend(clients["alice"], alice, clients["dave"], "dave")
    pending = call(clients["alice"], "post", "/api/v1/friends/requests", {"username": "erin"})
    assert pending.status_code == 201

    # Visibilità: Bob FRIENDS, Carol PUBLIC, Dave PRIVATE (non visibile).
    _set_privacy(clients["bob"], ratingsVisibility="FRIENDS")
    _set_privacy(clients["carol"], ratingsVisibility="PUBLIC")
    _set_privacy(clients["dave"], ratingsVisibility="PRIVATE")
    _set_privacy(clients["erin"], ratingsVisibility="PUBLIC")

    a = create_manual_anime(
        actor=owner,
        title_display="Amici Alfa",
        genre_slugs=["romance"],
        start_date=date(2021, 1, 1),
    )
    b = create_manual_anime(
        actor=owner,
        title_display="Amici Beta",
        genre_slugs=["romance"],
        start_date=date(2022, 1, 1),
    )
    c = create_manual_anime(
        actor=owner,
        title_display="Amici Gamma",
        genre_slugs=["action"],
        start_date=date(2023, 1, 1),
    )
    # Bob: A 8.0, B 8.0; Carol: A 9.0, B 8.0, C 7.5; Dave (privato): A 10.0;
    # Erin (non amica): B 10.0.
    _rate(bob, a, "8.0")
    _rate(bob, b, "8.0")
    _rate(carol, a, "9.0")
    _rate(carol, b, "8.0")
    _rate(carol, c, "7.5")
    _rate(dave, a, "10.0")
    _rate(erin, b, "10.0")
    # Alice ha una entry propria su A (per i filtri status/preferiti/tag).
    entry_a, _ = create_library_entry(alice, a.pk, status="COMPLETED", favorite=True)
    update_library_entry(alice, a.pk, version=entry_a.version, score=Decimal("6.0"))

    response = clients["alice"].get("/api/v1/rankings?source=friends")
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["source"] == "friends"
    assert body["scope"] == "friends-ratings:visible-friends"
    assert body["total"] == 3
    # A: (8.0+9.0)/2 = 8.5 (2 amici); B: (8.0+8.0)/2 = 8.0 (2); C: 7.5 (1)
    assert [item["title"] for item in body["items"]] == ["Amici Alfa", "Amici Beta", "Amici Gamma"]
    assert [item["friendsScore"] for item in body["items"]] == [8.5, 8.0, 7.5]
    assert [item["friendsVoteCount"] for item in body["items"]] == [2, 2, 1]
    assert [item["rank"] for item in body["items"]] == [1, 2, 3]
    assert body["items"][0]["personalScore"] is None
    # I voti privati di Dave e di Erin (non amica) non compaiono.
    assert "10" not in json.dumps([item["friendsScore"] for item in body["items"]])

    def titles(url: str) -> list[str]:
        res = clients["alice"].get(url)
        assert res.status_code == 200, (url, res.content)
        return [item["title"] for item in res.json()["items"]]

    assert titles("/api/v1/rankings?source=friends&genres=romance") == ["Amici Alfa", "Amici Beta"]
    assert titles("/api/v1/rankings?source=friends&status=COMPLETED") == ["Amici Alfa"]
    assert titles("/api/v1/rankings?source=friends&favorite=true") == ["Amici Alfa"]
    assert titles("/api/v1/rankings?source=friends&favorite=false") == []
    tag = call(clients["alice"], "post", "/api/v1/tags", {"name": "amici"}).json()
    assert titles(f"/api/v1/rankings?source=friends&tags={tag['id']}") == []
    call(clients["alice"], "put", f"/api/v1/library/{a.pk}/tags", {"tagIds": [tag["id"]]})
    assert titles(f"/api/v1/rankings?source=friends&tags={tag['id']}") == ["Amici Alfa"]

    # Paginazione keyset con media razionale esatta e posizioni coerenti.
    page1 = clients["alice"].get("/api/v1/rankings?source=friends&limit=2").json()
    assert [item["title"] for item in page1["items"]] == ["Amici Alfa", "Amici Beta"]
    cursor = page1["nextCursor"]
    assert cursor
    page2 = clients["alice"].get(f"/api/v1/rankings?source=friends&limit=2&cursor={cursor}").json()
    assert [item["rank"] for item in page2["items"]] == [3]
    assert [item["title"] for item in page2["items"]] == ["Amici Gamma"]
    wrong_filter = clients["alice"].get(
        f"/api/v1/rankings?source=friends&genres=action&limit=2&cursor={cursor}"
    )
    assert wrong_filter.status_code == 400
    assert wrong_filter.json()["error"]["code"] == "INVALID_CURSOR"
    tampered = cursor[:-2] + ("aa" if not cursor.endswith("aa") else "bb")
    tampered_response = clients["alice"].get(
        f"/api/v1/rankings?source=friends&cursor={tampered}"
    )
    assert tampered_response.status_code == 400

    # Bob (amico di Alice ma non viceversa con gli altri) vede solo i voti visibili di Alice
    # (Alice non ha impostato ratingsVisibility → default PRIVATE, quindi nessun voto).
    bob_body = clients["bob"].get("/api/v1/rankings?source=friends").json()
    assert bob_body["total"] == 0

    # Dopo il blocco Alice-Dave e la revoca consenso di Carol, i voti spariscono subito.
    assert call(clients["alice"], "post", "/api/v1/blocks", {"username": "dave"}).status_code == 201
    _set_privacy(clients["carol"], ratingsVisibility="PRIVATE")
    after = clients["alice"].get("/api/v1/rankings?source=friends").json()
    # Carol è PRIVATE e Dave bloccato: restano solo i voti di Bob su A e B.
    assert [item["title"] for item in after["items"]] == ["Amici Alfa", "Amici Beta"]
    assert [item["friendsScore"] for item in after["items"]] == [8.0, 8.0]


def test_compare_users_privacy_affinity_and_isolation(owner) -> None:
    alice = make_user("alice")
    bob = make_user("bob")
    make_user("carol")
    clients = {name: logged_client(name) for name in ("alice", "bob", "carol")}
    _add_friend(clients["alice"], alice, clients["bob"], "bob")
    _set_privacy(clients["bob"], profileVisibility="FRIENDS", ratingsVisibility="FRIENDS")

    anime_objs = []
    for index in range(5):
        anime = create_manual_anime(
            actor=owner,
            title_display=f"Confronto {index + 1}",
            genre_slugs=["romance"],
            start_date=date(2020 + index, 1, 1),
        )
        anime_objs.append(anime)
    # 5 titoli in comune + 1 solo di Alice + 1 solo di Bob.
    alice_scores = ["9.0", "8.0", "7.5", "9.5", "6.0"]
    bob_scores = ["8.0", "8.0", "6.5", "9.5", "5.0"]
    for anime, a_score, b_score in zip(anime_objs, alice_scores, bob_scores, strict=True):
        _rate(alice, anime, a_score)
        _rate(bob, anime, b_score)
    only_alice = create_manual_anime(actor=owner, title_display="Solo Alice")
    only_bob = create_manual_anime(actor=owner, title_display="Solo Bob")
    _rate(alice, only_alice, "10.0")
    _rate(bob, only_bob, "4.0")

    response = clients["alice"].get("/api/v1/users/bob/compare")
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["username"] == "bob"
    assert body["commonCount"] == 5
    assert body["affinityMinCommon"] == 5
    diffs = [item["difference"] for item in body["items"]]
    # Differenze: +1.0, 0.0, +1.0, 0.0, +1.0 -> media +0.6; MAE = 0.6
    assert diffs == [1.0, 0.0, 1.0, 0.0, 1.0]
    assert body["averageDifference"] == 0.6
    # affinity = 100 * (1 - 0.6/9) = 93.333... -> 93.3
    assert body["affinity"] == 93.3
    assert [item["title"] for item in body["items"]] == [
        f"Confronto {index + 1}" for index in range(5)
    ]
    assert body["items"][0] == {
        "animeId": anime_objs[0].pk,
        "title": "Confronto 1",
        "titleOriginal": "",
        "myScore": 9.0,
        "theirScore": 8.0,
        "difference": 1.0,
    }

    # Meno di 5 titoli in comune: affinity null.
    carol_friend = make_user("dave")
    dave = logged_client("dave")
    _add_friend(clients["alice"], alice, dave, "dave")
    _set_privacy(dave, profileVisibility="FRIENDS", ratingsVisibility="FRIENDS")
    _rate(carol_friend, anime_objs[0], "7.0")
    small = clients["alice"].get("/api/v1/users/dave/compare").json()
    assert small["commonCount"] == 1
    assert small["affinity"] is None

    # Privacy: Carol estranea e profilo FRIENDS -> 404; anche se pubblico senza ratings -> 404.
    assert clients["carol"].get("/api/v1/users/bob/compare").status_code == 404
    _set_privacy(clients["bob"], profileVisibility="PUBLIC", ratingsVisibility="PRIVATE")
    assert clients["carol"].get("/api/v1/users/bob/compare").status_code == 404
    _set_privacy(clients["bob"], ratingsVisibility="FRIENDS")
    # Ora Carol è estranea ma profilo PUBLIC e ratings FRIENDS -> ratings non visibili → 404.
    assert clients["carol"].get("/api/v1/users/bob/compare").status_code == 404
    _set_privacy(clients["bob"], ratingsVisibility="PUBLIC")
    carol_compare = clients["carol"].get("/api/v1/users/bob/compare")
    assert carol_compare.status_code == 200
    assert carol_compare.json()["commonCount"] == 0
    assert carol_compare.json()["averageDifference"] is None
    assert carol_compare.json()["affinity"] is None

    # Self, inesistente, bloccato.
    assert clients["alice"].get("/api/v1/users/alice/compare").status_code == 400
    assert clients["alice"].get("/api/v1/users/nessuno/compare").status_code == 404
    assert Client().get("/api/v1/users/bob/compare").status_code == 401
    # Richiesta pendente non concede accesso.
    make_user("pending_u")
    call(clients["alice"], "post", "/api/v1/friends/requests", {"username": "pending_u"})
    pending_client = logged_client("pending_u")
    _set_privacy(pending_client, profileVisibility="FRIENDS", ratingsVisibility="FRIENDS")
    # Richiesta pendente: non concede accesso alle sezioni FRIENDS.
    assert clients["alice"].get("/api/v1/users/pending_u/compare").status_code == 404
    # Blocco: nega confronto in entrambe le direzioni.
    call(clients["bob"], "post", "/api/v1/blocks", {"username": "alice"})
    assert clients["alice"].get("/api/v1/users/bob/compare").status_code == 404
    assert clients["bob"].get("/api/v1/users/alice/compare").status_code == 404


def test_friend_ratings_detail_endpoints_and_community_aggregate_threshold(owner, alice) -> None:
    anime = create_manual_anime(actor=owner, title_display="Dettaglio Amici")
    # Amico Bob con voto visibile; amico Carol con voto privato; estraneo Dave con voto pubblico.
    alice_user = get_user_model().objects.get(username="alice")
    for name in ("bob", "carol"):
        make_user(name)
        client = logged_client(name)
        _add_friend(alice, alice_user, client, name)
        _set_privacy(client, ratingsVisibility="FRIENDS" if name == "bob" else "PRIVATE")
    bob_user = get_user_model().objects.get(username="bob")
    carol_user = get_user_model().objects.get(username="carol")
    _rate(bob_user, anime, "8.5")
    _rate(carol_user, anime, "10.0")
    dave = make_user("dave")
    dave_client = logged_client("dave")
    _set_privacy(dave_client, ratingsVisibility="PUBLIC")
    _rate(dave, anime, "9.0")

    friend_ratings = alice.get(f"/api/v1/anime/{anime.pk}/friends-ratings")
    assert friend_ratings.status_code == 200, friend_ratings.content
    body = friend_ratings.json()
    assert body["animeId"] == anime.pk
    assert body["items"] == [
        {"username": "bob", "displayName": "bob", "avatarUrl": None, "score": 8.5}
    ]
    assert "email" not in friend_ratings.content.decode()
    assert carol_user.username not in friend_ratings.content.decode()
    assert alice.get("/api/v1/anime/999999/friends-ratings").status_code == 404
    assert Client().get(f"/api/v1/anime/{anime.pk}/friends-ratings").status_code == 401

    # Community disattivata di default: endpoint enabled false, ranking 400.
    disabled = alice.get(f"/api/v1/anime/{anime.pk}/community-rating")
    assert disabled.status_code == 200
    assert disabled.json() == {
        "animeId": anime.pk,
        "enabled": False,
        "threshold": 5,
        "sufficient": False,
        "eligibleCount": None,
        "averageScore": None,
    }
    assert alice.get("/api/v1/rankings?source=community").status_code == 400
    assert alice.get("/api/v1/anime/999999/community-rating").status_code == 404

    # Attivazione feature flag via AppSetting (solo Super Admin).
    update_app_settings(owner, feature_flags={"community_enabled": True})

    # 4 utenti con consenso (Alice 6, Bob 7, Carol 8, Dave 9) + Erin 10 senza consenso.
    for index, (username, consent) in enumerate(
        [("alice", True), ("bob", True), ("carol", True), ("dave", True), ("erin", False)]
    ):
        if username == "erin":
            make_user("erin")
        user = get_user_model().objects.get(username=username)
        client = logged_client(username)
        if consent:
            _set_privacy(client, aggregateContribution=True)
        _rate(user, anime, str(6 + index))
    below = alice.get(f"/api/v1/anime/{anime.pk}/community-rating").json()
    assert below["enabled"] is True
    assert below["sufficient"] is False
    assert below["eligibleCount"] is None
    assert below["averageScore"] is None
    assert alice.get("/api/v1/rankings?source=community").json()["items"] == []

    # Quinto contributore con consenso (Frank 8): (6+7+8+9+8)/5 = 7.6.
    make_user("frank")
    frank = get_user_model().objects.get(username="frank")
    frank_client = logged_client("frank")
    _set_privacy(frank_client, aggregateContribution=True)
    _rate(frank, anime, "8.0")
    sufficient = alice.get(f"/api/v1/anime/{anime.pk}/community-rating").json()
    assert sufficient["enabled"] is True
    assert sufficient["sufficient"] is True
    assert sufficient["eligibleCount"] == 5
    assert sufficient["averageScore"] == 7.6
    assert "alice" not in json.dumps(sufficient) and "bob" not in json.dumps(sufficient)

    # Sesto contributore (Grace 7): (6+7+8+9+8+7)/6 = 7.5.
    make_user("grace")
    grace = get_user_model().objects.get(username="grace")
    grace_client = logged_client("grace")
    _set_privacy(grace_client, aggregateContribution=True)
    _rate(grace, anime, "7.0")
    assert alice.get(f"/api/v1/anime/{anime.pk}/community-rating").json()["averageScore"] == 7.5

    # Un utente sospeso viene escluso immediatamente: restano 5 contribuenti, media 7.6.
    from apps.accounts.services import suspend_user

    suspend_user(bob_user.pk, actor=owner)
    after_suspend = alice.get(f"/api/v1/anime/{anime.pk}/community-rating").json()
    assert after_suspend["eligibleCount"] == 5
    assert after_suspend["averageScore"] == 7.6

    # Revoca consenso di Carol → 4 contribuenti → dati insufficienti.
    carol = get_user_model().objects.get(username="carol")
    carol.privacy.aggregate_contribution = False
    carol.privacy.save(update_fields=["aggregate_contribution"])
    after_revoke = alice.get(f"/api/v1/anime/{anime.pk}/community-rating").json()
    assert after_revoke["sufficient"] is False
    assert after_revoke["eligibleCount"] is None
    assert after_revoke["averageScore"] is None


def test_community_ranking_order_filters_pagination_and_dynamic_collection(owner) -> None:
    update_app_settings(owner, feature_flags={"community_enabled": True})
    voters = [make_user(f"voter{i}") for i in range(5)]
    voter_clients = [logged_client(f"voter{i}") for i in range(5)]
    for client in voter_clients:
        _set_privacy(client, aggregateContribution=True)
    a = create_manual_anime(
        actor=owner,
        title_display="Community Alfa",
        genre_slugs=["romance"],
        start_date=date(2020, 1, 1),
    )
    b = create_manual_anime(
        actor=owner,
        title_display="Community Beta",
        genre_slugs=["romance"],
        start_date=date(2021, 1, 1),
    )
    c = create_manual_anime(
        actor=owner,
        title_display="Community Gamma",
        genre_slugs=["action"],
        start_date=date(2022, 1, 1),
    )
    # A: cinque 9.0 → media 9.0; B: cinque 9.0 → pari media, stesso conteggio, titolo dopo;
    # C: cinque 7.0. Un titolo con soli 4 voti è escluso.
    for user in voters:
        _rate(user, a, "9.0")
        _rate(user, b, "9.0")
        _rate(user, c, "7.0")
    partial = create_manual_anime(actor=owner, title_display="Community Parziale")
    for user in voters[:4]:
        _rate(user, partial, "10.0")

    viewer = make_user("viewer")
    viewer_client = logged_client("viewer")
    entry_a, _ = create_library_entry(viewer, a.pk, status="COMPLETED", favorite=True)
    update_library_entry(viewer, a.pk, version=entry_a.version, score=Decimal("8.0"))
    response = viewer_client.get("/api/v1/rankings?source=community")
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["source"] == "community"
    assert body["scope"] == "community-internal:consented-votes:minContributors=5"
    assert body["total"] == 3
    assert [item["title"] for item in body["items"]] == [
        "Community Alfa",
        "Community Beta",
        "Community Gamma",
    ]
    assert [item["communityScore"] for item in body["items"]] == [9.0, 9.0, 7.0]
    assert [item["communityVoteCount"] for item in body["items"]] == [5, 5, 5]

    romance_body = viewer_client.get(
        "/api/v1/rankings?source=community&genres=romance"
    ).json()
    assert [item["title"] for item in romance_body["items"]] == [
        "Community Alfa",
        "Community Beta",
    ]
    assert [
        item["title"]
        for item in viewer_client.get("/api/v1/rankings?source=community&status=COMPLETED").json()[
            "items"
        ]
    ] == ["Community Alfa"]

    page1 = viewer_client.get("/api/v1/rankings?source=community&limit=2").json()
    assert [item["title"] for item in page1["items"]] == ["Community Alfa", "Community Beta"]
    cursor = page1["nextCursor"]
    page2 = viewer_client.get(f"/api/v1/rankings?source=community&limit=2&cursor={cursor}").json()
    assert [item["rank"] for item in page2["items"]] == [3]
    assert [item["title"] for item in page2["items"]] == ["Community Gamma"]
    wrong_filter = viewer_client.get(
        f"/api/v1/rankings?source=community&genres=action&limit=2&cursor={cursor}"
    )
    assert wrong_filter.status_code == 400
    assert wrong_filter.json()["error"]["code"] == "INVALID_CURSOR"

    # Collezione dinamica con sorgente community + paginazione.
    coll = call(
        viewer_client,
        "post",
        "/api/v1/collections",
        {
            "name": "Community romance",
            "kind": "DYNAMIC",
            "filterConfig": {"source": "community", "genres": ["romance"]},
        },
    )
    assert coll.status_code == 201, coll.content
    cid = coll.json()["id"]
    results = viewer_client.get(f"/api/v1/collections/{cid}/results?limit=1").json()
    assert results["source"] == "community"
    assert results["scope"] == "community-internal:consented-votes:minContributors=5"
    assert results["total"] == 2
    assert [item["title"] for item in results["items"]] == ["Community Alfa"]
    page2 = viewer_client.get(
        f"/api/v1/collections/{cid}/results?limit=1&cursor={results['nextCursor']}"
    ).json()
    assert [item["title"] for item in page2["items"]] == ["Community Beta"]
    assert [item["rank"] for item in page2["items"]] == [2]

    # Flag disattivato: la sorgente community non è disponibile.
    update_app_settings(owner, feature_flags={"community_enabled": False})
    assert viewer_client.get("/api/v1/rankings?source=community").status_code == 400
    assert viewer_client.get(f"/api/v1/collections/{cid}/results").status_code == 400


def test_reports_visibility_duplicates_moderation_and_admin_permissions(owner) -> None:
    author = make_user("author")
    author_client = logged_client("author")
    reporter = make_user("reporter")
    reporter_client = logged_client("reporter")
    _add_friend(author_client, author, reporter_client, "reporter")
    _set_privacy(author_client, profileVisibility="FRIENDS", reviewsVisibility="FRIENDS")
    anime = create_manual_anime(actor=owner, title_display="Segnalazione Anime")
    create_library_entry(author, anime.pk)
    created_review = call(
        author_client,
        "put",
        f"/api/v1/library/{anime.pk}/review",
        {"body": "Recensione condivisa", "spoiler": False, "visibility": "FRIENDS"},
    )
    assert created_review.status_code == 200, created_review.content
    public_review_id = Review.objects.get(
        user_anime__user=author, user_anime__anime=anime
    ).pk
    profile = reporter_client.get("/api/v1/users/author").json()
    assert profile["reviews"][0]["id"] == public_review_id

    anon_report = Client().post(
        "/api/v1/reports", data="{}", content_type="application/json"
    )
    assert anon_report.status_code == 401
    created = call(
        reporter_client,
        "post",
        "/api/v1/reports",
        {"targetType": "REVIEW", "targetId": public_review_id, "reason": "  Contenuto offensivo  "},
    )
    assert created.status_code == 201, created.content
    body = created.json()
    assert body["status"] == "OPEN"
    assert body["targetType"] == "REVIEW" and body["targetId"] == public_review_id
    assert body["reason"] == "Contenuto offensivo"
    report_id = body["id"]
    assert AuditLog.objects.filter(action="REPORT_CREATED", target_id=str(report_id)).exists()

    # Duplicato aperto rifiutato; validazione campi.
    duplicate = call(
        reporter_client,
        "post",
        "/api/v1/reports",
        {"targetType": "REVIEW", "targetId": public_review_id, "reason": "Ancora"},
    )
    assert duplicate.status_code == 400
    for bad in (
        {"targetType": "PROFILE", "targetId": 1, "reason": "x"},
        {"targetType": "REVIEW", "targetId": public_review_id, "reason": "   "},
        {"targetType": "REVIEW", "targetId": public_review_id, "reason": "x" * 1001},
        {"targetType": "REVIEW", "targetId": public_review_id, "reason": "x", "extra": 1},
    ):
        res = call(reporter_client, "post", "/api/v1/reports", bad)
        assert res.status_code in (400, 422), (bad, res.content)
    missing_review = call(
        reporter_client,
        "post",
        "/api/v1/reports",
        {"targetType": "REVIEW", "targetId": 999999, "reason": "x"},
    )
    assert missing_review.status_code == 404

    # Contenuto non visibile: recensione PRIVATE / autore bloccato / estraneo.
    private_review = call(
        author_client,
        "put",
        f"/api/v1/library/{anime.pk}/review",
        {"body": "Privata", "visibility": "PRIVATE"},
    ).json()
    assert private_review["body"] == "Privata"
    # La recensione è una sola per entry: ora quella visibile è PRIVATE.
    hidden_attempt = call(
        reporter_client,
        "post",
        "/api/v1/reports",
        {"targetType": "REVIEW", "targetId": public_review_id, "reason": "x"},
    )
    assert hidden_attempt.status_code == 404
    _set_privacy(author_client, profileVisibility="PUBLIC", reviewsVisibility="PUBLIC")
    call(
        author_client,
        "put",
        f"/api/v1/library/{anime.pk}/review",
        {"body": "Recensione pubblica", "visibility": "PUBLIC"},
    )
    make_user("stranger")
    stranger_client = logged_client("stranger")
    ok = call(
        stranger_client,
        "post",
        "/api/v1/reports",
        {"targetType": "REVIEW", "targetId": public_review_id, "reason": "Segnalazione pubblica"},
    )
    assert ok.status_code == 201

    # Moderazione: un utente ordinario non può; Admin nativo con permesso sì.
    with pytest.raises(ReportPermissionError):
        moderate_report(reporter, report_id, action="dismiss")
    admin_user = make_user("moderatore")
    admin_user.is_staff = True
    admin_user.save(update_fields=["is_staff"])
    admin_user.groups.add(Group.objects.get(name="Admin"))
    dismissed = moderate_report(admin_user, report_id, action="dismiss")
    assert dismissed.status == "DISMISSED"
    assert dismissed.moderator_id == admin_user.pk and dismissed.resolved_at is not None
    assert Review.objects.get(pk=public_review_id).hidden_by_moderation is False
    assert AuditLog.objects.filter(action="REPORT_DISMISSED", target_id=str(report_id)).exists()
    with pytest.raises(ReportValidationError):
        moderate_report(admin_user, report_id, action="action_taken")

    # Azione su una seconda segnalazione: la recensione viene nascosta dal profilo.
    second_report_id = ok.json()["id"]
    actioned = moderate_report(admin_user, second_report_id, action="action_taken")
    assert actioned.status == "ACTION_TAKEN"
    review = Review.objects.get(pk=public_review_id)
    assert review.hidden_by_moderation is True
    action_log = AuditLog.objects.filter(
        action="REPORT_ACTION_TAKEN", target_id=str(second_report_id)
    )
    assert action_log.exists()
    profile_after = stranger_client.get("/api/v1/users/author").json()
    assert profile_after["reviews"] == []
    # Un contenuto nascosto non è più segnalabile.
    blocked_report = call(
        stranger_client,
        "post",
        "/api/v1/reports",
        {"targetType": "REVIEW", "targetId": public_review_id, "reason": "Ancora"},
    )
    assert blocked_report.status_code == 404
    # Un utente senza permesso non può creare segnalazioni senza CSRF.
    no_csrf = Client(enforce_csrf_checks=True)
    no_csrf.force_login(reporter)
    rejected = no_csrf.post(
        "/api/v1/reports",
        data=json.dumps({"targetType": "REVIEW", "targetId": public_review_id, "reason": "x"}),
        content_type="application/json",
    )
    assert rejected.status_code == 403
