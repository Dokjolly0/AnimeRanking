"""Test API e dominio v0.3: collezioni manuali, filtri dinamici, versioni e cursori."""

from __future__ import annotations

import json
from decimal import Decimal

import pytest
from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.test import Client

from apps.catalog.models import Anime
from apps.catalog.services import create_manual_anime
from apps.library.models import UserAnime
from apps.library.services import create_library_entry, update_library_entry
from apps.rankings.models import Collection, CollectionItem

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


def _manual(client: Client, name: str = "Comfort anime", **extra) -> dict:
    response = call(
        client,
        "post",
        "/api/v1/collections",
        {"name": name, "description": "Lista personale", "kind": "MANUAL", **extra},
    )
    assert response.status_code == 201, response.content
    return response.json()


def _dynamic(client: Client, name: str, filter_config: dict) -> dict:
    response = call(
        client,
        "post",
        "/api/v1/collections",
        {"name": name, "kind": "DYNAMIC", "filterConfig": filter_config},
    )
    assert response.status_code == 201, response.content
    return response.json()


def test_manual_collection_crud_items_and_isolation(alice, bob, make_anime) -> None:
    assert Client().get("/api/v1/collections").status_code == 401
    a = make_anime("Collezione A")
    b = make_anime("Collezione B")
    c = make_anime("Collezione C")

    created = _manual(alice)
    cid = created["id"]
    assert created["kind"] == "MANUAL"
    assert created["visibility"] == "PRIVATE"
    assert created["version"] == 1
    assert created["itemCount"] == 0
    assert created["filterConfig"] is None
    assert created["items"] == []

    # Nome obbligatorio, tipo/visibilità validi, campi extra rifiutati.
    for bad in (
        {"name": "  ", "kind": "MANUAL"},
        {"name": "X", "kind": "ALTRO"},
        {"name": "X", "kind": "MANUAL", "visibility": "AMICI"},
        {"name": "X", "kind": "MANUAL", "filterConfig": {"source": "personal"}},
        {"name": "X", "kind": "DYNAMIC"},
        {"name": "X", "kind": "MANUAL", "extra": 1},
    ):
        response = call(alice, "post", "/api/v1/collections", bad)
        assert response.status_code in (400, 422), (bad, response.content)

    # Add item in coda.
    for anime in (b, a, c):
        response = call(
            alice,
            "post",
            f"/api/v1/collections/{cid}/items",
            {"version": created["version"], "animeId": anime.pk},
        )
        assert response.status_code == 200, response.content
        created = response.json()
    assert [(item["anime"]["titleDisplay"], item["position"]) for item in created["items"]] == [
        ("Collezione B", 0),
        ("Collezione A", 1),
        ("Collezione C", 2),
    ]
    assert created["version"] == 4
    assert created["itemCount"] == 3

    # Duplicato e anime inesistente.
    duplicate = call(
        alice,
        "post",
        f"/api/v1/collections/{cid}/items",
        {"version": created["version"], "animeId": a.pk},
    )
    assert duplicate.status_code == 400
    missing = call(
        alice,
        "post",
        f"/api/v1/collections/{cid}/items",
        {"version": created["version"], "animeId": 999999},
    )
    assert missing.status_code == 404

    # Riordino: posizioni aggiornate, versione incrementata.
    reordered = call(
        alice,
        "put",
        f"/api/v1/collections/{cid}/order",
        {"version": created["version"], "animeIds": [c.pk, b.pk, a.pk]},
    )
    assert reordered.status_code == 200, reordered.content
    body = reordered.json()
    assert [item["animeId"] for item in body["items"]] == [c.pk, b.pk, a.pk]
    assert [item["position"] for item in body["items"]] == [0, 1, 2]
    assert body["version"] == created["version"] + 1

    # Versione obsoleta -> 409 VERSION_CONFLICT con currentVersion, nessuna modifica.
    stale = call(
        alice,
        "put",
        f"/api/v1/collections/{cid}/order",
        {"version": body["version"] - 1, "animeIds": [a.pk, b.pk, c.pk]},
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "VERSION_CONFLICT"
    assert stale.json()["error"]["details"]["currentVersion"] == body["version"]
    assert list(
        CollectionItem.objects.filter(collection_id=cid)
        .order_by("position")
        .values_list("anime_id", flat=True)
    ) == [c.pk, b.pk, a.pk]

    # Permutazione non valida.
    for bad_ids in ([a.pk, b.pk], [a.pk, b.pk, b.pk], [a.pk, b.pk, 999999]):
        bad = call(
            alice,
            "put",
            f"/api/v1/collections/{cid}/order",
            {"version": body["version"], "animeIds": bad_ids},
        )
        assert bad.status_code == 400, bad_ids

    # Rimozione compatta le posizioni.
    removed = call(
        alice,
        "delete",
        f"/api/v1/collections/{cid}/items/{b.pk}?version={body['version']}",
    )
    assert removed.status_code == 200, removed.content
    body = removed.json()
    assert [item["animeId"] for item in body["items"]] == [c.pk, a.pk]
    assert [item["position"] for item in body["items"]] == [0, 1]
    missing_delete = call(
        alice,
        "delete",
        f"/api/v1/collections/{cid}/items/{b.pk}?version={body['version']}",
    )
    assert missing_delete.status_code == 404

    # PATCH con versione, descrizione/visibilità/nome.
    patched = call(
        alice,
        "patch",
        f"/api/v1/collections/{cid}",
        {
            "version": body["version"],
            "name": "Preferiti assoluti",
            "description": "Aggiornata",
            "visibility": "FRIENDS",
        },
    )
    assert patched.status_code == 200, patched.content
    body = patched.json()
    assert body["name"] == "Preferiti assoluti"
    assert body["description"] == "Aggiornata"
    assert body["visibility"] == "FRIENDS"
    stale_patch = call(
        alice, "patch", f"/api/v1/collections/{cid}", {"version": 1, "name": "Vecchia"}
    )
    assert stale_patch.status_code == 409

    # Isolamento: Bob non vede né modifica nulla di Alice (404 neutro).
    assert bob.get("/api/v1/collections").json() == []
    assert bob.get(f"/api/v1/collections/{cid}").status_code == 404
    bob_patch = call(
        bob,
        "patch",
        f"/api/v1/collections/{cid}",
        {"version": body["version"], "name": "Hack"},
    )
    assert bob_patch.status_code == 404
    assert call(bob, "delete", f"/api/v1/collections/{cid}").status_code == 404
    assert (
        call(
            bob,
            "post",
            f"/api/v1/collections/{cid}/items",
            {"version": body["version"], "animeId": a.pk},
        ).status_code
        == 404
    )
    assert (
        call(
            bob,
            "put",
            f"/api/v1/collections/{cid}/order",
            {"version": body["version"], "animeIds": [a.pk, c.pk]},
        ).status_code
        == 404
    )
    assert Collection.objects.filter(pk=cid).exists()

    # Senza CSRF nessuna mutazione.
    no_csrf = Client(enforce_csrf_checks=True)
    no_csrf.force_login(get_user_model().objects.get(username="alice"))
    rejected = no_csrf.post(
        "/api/v1/collections",
        data=json.dumps({"name": "NoCsrf", "kind": "MANUAL"}),
        content_type="application/json",
    )
    assert rejected.status_code == 403
    assert not Collection.objects.filter(name="NoCsrf").exists()

    # DELETE cascata elementi.
    assert call(alice, "delete", f"/api/v1/collections/{cid}").status_code == 204
    assert alice.get(f"/api/v1/collections/{cid}").status_code == 404
    assert not CollectionItem.objects.filter(collection_id=cid).exists()


def test_manual_order_independent_from_votes(alice, owner, make_anime) -> None:
    user = get_user_model().objects.get(username="alice")
    a = make_anime("Manuale A")
    b = make_anime("Manuale B")
    create_library_entry(user, a.pk, score=Decimal("9.5"))
    create_library_entry(user, b.pk, score=Decimal("6.0"))
    collection = _manual(alice, "Top manuale")
    cid = collection["id"]
    for anime in (b, a):  # ordine manuale: B prima di A
        collection = call(
            alice,
            "post",
            f"/api/v1/collections/{cid}/items",
            {"version": collection["version"], "animeId": anime.pk},
        ).json()
    first = alice.get(f"/api/v1/collections/{cid}").json()
    assert [item["animeId"] for item in first["items"]] == [b.pk, a.pk]

    # Cambiare i voti non cambia l'ordine manuale.
    entry = UserAnime.objects.get(user=user, anime=a)
    update_library_entry(user, a.pk, version=entry.version, score=Decimal("5.0"))
    after = alice.get(f"/api/v1/collections/{cid}").json()
    assert [item["animeId"] for item in after["items"]] == [b.pk, a.pk]
    assert after["version"] == first["version"]


def test_dynamic_collection_filters_results_pagination_and_update_invalidation(
    alice, bob, owner, make_anime
) -> None:
    user = get_user_model().objects.get(username="alice")
    a = make_anime("Dinamica A", genre_slugs=["romance", "comedy"])
    b = make_anime("Dinamica B", genre_slugs=["romance", "drama"])
    c = make_anime("Dinamica C", genre_slugs=["action"])
    fixtures = (
        (a, "9.5", "COMPLETED"),
        (b, "8.0", "WATCHING"),
        (c, "9.9", "COMPLETED"),
    )
    for anime, score, status in fixtures:
        create_library_entry(user, anime.pk, status=status)
        entry = UserAnime.objects.get(user=user, anime=anime)
        update_library_entry(user, anime.pk, version=entry.version, score=Decimal(score))
    alice_tag = call(alice, "post", "/api/v1/tags", {"name": "comfort"}).json()
    bob_tag = call(bob, "post", "/api/v1/tags", {"name": "bob"}).json()
    call(alice, "put", f"/api/v1/library/{a.pk}/tags", {"tagIds": [alice_tag["id"]]})
    call(alice, "put", f"/api/v1/library/{b.pk}/tags", {"tagIds": [alice_tag["id"]]})

    dynamic = _dynamic(
        alice,
        "Romance completati",
        {
            "source": "personal",
            "genres": ["romance"],
            "genreMode": "all",
            "status": "COMPLETED",
            "favorite": None,
            "yearFrom": None,
            "yearTo": None,
            "format": None,
            "tags": [alice_tag["id"]],
            "tagMode": "all",
            "spoilerTags": "include",
        },
    )
    cid = dynamic["id"]
    assert dynamic["kind"] == "DYNAMIC"
    assert dynamic["filterConfig"]["schemaVersion"] == 1
    assert dynamic["filterConfig"]["genres"] == ["romance"]

    # Una collezione dinamica non accetta elementi espliciti né riordino.
    assert (
        call(
            alice,
            "post",
            f"/api/v1/collections/{cid}/items",
            {"version": dynamic["version"], "animeId": a.pk},
        ).status_code
        == 400
    )
    assert (
        call(
            alice,
            "put",
            f"/api/v1/collections/{cid}/order",
            {"version": dynamic["version"], "animeIds": []},
        ).status_code
        == 400
    )
    # Una manuale non accetta filterConfig in PATCH.
    manual = _manual(alice, "Solo manuale")
    manual_patch = call(
        alice,
        "patch",
        f"/api/v1/collections/{manual['id']}",
        {"version": manual["version"], "filterConfig": {"source": "personal"}},
    )
    assert manual_patch.status_code == 400

    results = alice.get(f"/api/v1/collections/{cid}/results")
    assert results.status_code == 200, results.content
    body = results.json()
    assert body["collectionId"] == cid
    assert body["name"] == "Romance completati"
    assert body["source"] == "personal"
    assert body["scope"] == "my-rated-anime"
    assert body["total"] == 1
    assert [item["title"] for item in body["items"]] == ["Dinamica A"]

    # Paginazione con cursore firmato legato a collezione/versione/configurazione.
    broad = _dynamic(alice, "Romance tutti", {"source": "personal", "genres": ["romance"]})
    bid = broad["id"]
    page1 = alice.get(f"/api/v1/collections/{bid}/results?limit=1")
    assert page1.status_code == 200, page1.content
    assert page1.json()["total"] == 2
    assert [item["title"] for item in page1.json()["items"]] == ["Dinamica A"]
    cursor = page1.json()["nextCursor"]
    assert cursor
    page2 = alice.get(f"/api/v1/collections/{bid}/results?limit=1&cursor={cursor}")
    assert page2.status_code == 200, page2.content
    assert [item["title"] for item in page2.json()["items"]] == ["Dinamica B"]
    assert page2.json()["nextCursor"] is None

    # Cursore di una collezione non è valido per un'altra.
    wrong_collection = alice.get(
        f"/api/v1/collections/{cid}/results?limit=1&cursor={cursor}"
    )
    assert wrong_collection.status_code == 400
    assert wrong_collection.json()["error"]["code"] == "INVALID_CURSOR"

    # Aggiornare la configurazione cambia i risultati e invalida il vecchio cursore.
    updated = call(
        alice,
        "patch",
        f"/api/v1/collections/{bid}",
        {
            "version": broad["version"],
            "filterConfig": {"source": "personal", "genres": ["romance"], "status": "WATCHING"},
        },
    )
    assert updated.status_code == 200, updated.content
    assert updated.json()["version"] == broad["version"] + 1
    stale_cursor = alice.get(
        f"/api/v1/collections/{bid}/results?limit=1&cursor={cursor}"
    )
    assert stale_cursor.status_code == 400
    assert stale_cursor.json()["error"]["code"] == "INVALID_CURSOR"
    assert [
        item["title"] for item in alice.get(f"/api/v1/collections/{bid}/results").json()["items"]
    ] == ["Dinamica B"]

    # Configurazioni non valide.
    for bad_config in (
        {"source": "manual"},
        {"source": "personal", "genres": ["inesistente"]},
        {"source": "personal", "genreMode": "xor"},
        {"source": "personal", "status": "FINITO"},
        {"source": "personal", "yearFrom": 2025, "yearTo": 2020},
        {"source": "personal", "tags": [bob_tag["id"]]},
        {"source": "personal", "tags": ["x"]},
        {"source": "personal", "tagMode": "xor"},
        {"source": "personal", "spoilerTags": "forse"},
        {"source": "criterion"},
        {"source": "criterion", "criterion": "inesistente"},
        {"source": "personal", "criterion": "plot"},
        {"source": "personal", "chiaveIgnota": 1},
        {"source": "personal", "favorite": "si"},
    ):
        response = call(
            alice,
            "post",
            "/api/v1/collections",
            {"name": "Bad", "kind": "DYNAMIC", "filterConfig": bad_config},
        )
        assert response.status_code == 400, (bad_config, response.content)
        assert response.json()["error"]["code"] == "VALIDATION_ERROR"

    # Collezione manuale non ha results.
    assert alice.get(f"/api/v1/collections/{manual['id']}/results").status_code == 400

    # Bob non vede risultati né collezione.
    assert bob.get(f"/api/v1/collections/{bid}/results").status_code == 404


def test_dynamic_external_criterion_and_export(alice, owner, make_anime) -> None:
    from datetime import UTC, datetime

    from apps.catalog.providers.base import ProviderRating
    from apps.catalog.services import link_external_ref, record_external_rating
    from apps.ratings.services import set_secondary_ratings

    user = get_user_model().objects.get(username="alice")
    a = make_anime("Esterna A", genre_slugs=["romance"])
    b = make_anime("Esterna B", genre_slugs=["romance"])
    for anime, raw in ((a, 85), (b, 90)):
        ref = link_external_ref(anime=anime, provider="fake", external_id=f"coll-{anime.pk}")
        record_external_rating(
            ref,
            ProviderRating(
                raw_score=Decimal(raw),
                raw_scale_min=Decimal("0"),
                raw_scale_max=Decimal("100"),
                vote_count=100,
                fetched_at=datetime(2026, 12, 19, 12, 0, tzinfo=UTC),
            ),
        )
    create_library_entry(user, a.pk, score=Decimal("9.0"))
    create_library_entry(user, b.pk, score=Decimal("7.0"))
    set_secondary_ratings(user, a.pk, {"plot": "8.5"})
    set_secondary_ratings(user, b.pk, {"plot": "9.5"})

    external = _dynamic(
        alice,
        "Esterni romance",
        {"source": "external", "genres": ["romance"], "provider": "fake"},
    )
    ext_results = alice.get(f"/api/v1/collections/{external['id']}/results")
    assert ext_results.status_code == 200, ext_results.content
    ext_body = ext_results.json()
    assert ext_body["scope"] == "external-snapshots:provider=fake"
    assert [item["title"] for item in ext_body["items"]] == ["Esterna B", "Esterna A"]
    assert [item["externalScore"] for item in ext_body["items"]] == [9.0, 8.5]

    criterion = _dynamic(
        alice, "Miglior trama", {"source": "criterion", "criterion": "plot"}
    )
    crit_results = alice.get(f"/api/v1/collections/{criterion['id']}/results").json()
    assert crit_results["criterionKey"] == "plot"
    assert crit_results["criterionLabel"] == "Trama"
    assert crit_results["scope"] == "my-criterion:plot"
    assert [item["title"] for item in crit_results["items"]] == ["Esterna B", "Esterna A"]
    assert [item["criterionScore"] for item in crit_results["items"]] == [9.5, 8.5]

    # Export include le collezioni (manuale e dinamica) solo dell'utente.
    manual = _manual(alice, "Export manuale")
    call(
        alice,
        "post",
        f"/api/v1/collections/{manual['id']}/items",
        {"version": manual["version"], "animeId": a.pk},
    )
    export = json.loads(alice.get("/api/v1/me/export").content)
    by_name = {collection["name"]: collection for collection in export["collections"]}
    assert set(by_name) == {"Export manuale", "Esterni romance", "Miglior trama"}
    assert by_name["Export manuale"]["kind"] == "MANUAL"
    assert by_name["Export manuale"]["items"] == [
        {"position": 0, "animeRef": {"internalId": a.pk}, "title": "Esterna A"}
    ]
    assert by_name["Esterni romance"]["filterConfig"]["source"] == "external"
    assert by_name["Miglior trama"]["filterConfig"]["criterion"] == "plot"
