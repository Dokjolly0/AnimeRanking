"""Test v0.3: export CSV con neutralizzazione formule, import JSON/CSV in due fasi."""

from __future__ import annotations

import csv
import io
import json
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client

from apps.catalog.models import Anime
from apps.catalog.providers.base import ProviderRating
from apps.catalog.services import (
    create_manual_anime,
    link_external_ref,
    record_external_rating,
)
from apps.library.export import CSV_HEADERS
from apps.library.importing import MAX_IMPORT_BYTES, ImportValidationError, create_import_preview
from apps.library.models import ImportJob, UserAnime
from apps.library.services import create_library_entry, delete_library_entry
from apps.ratings.models import Review, UserAnimeRating
from apps.tags.models import PersonalTag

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


def upload(
    client: Client,
    filename: str,
    content: str | bytes,
    conflict_strategy: str = "keep_local",
    *,
    csrf: bool = True,
):
    raw = content.encode("utf-8") if isinstance(content, str) else content
    uploaded = SimpleUploadedFile(
        filename,
        raw,
        content_type="application/json" if filename.endswith(".json") else "text/csv",
    )
    headers = {"HTTP_X_CSRFTOKEN": csrf_token(client)} if csrf else {}
    return client.post(
        "/api/v1/imports/preview",
        data={"file": uploaded, "conflictStrategy": conflict_strategy},
        **headers,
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


def _add_external(anime: Anime, external_id: str, raw: int = 85, provider: str = "fake"):
    ref = link_external_ref(anime=anime, provider=provider, external_id=external_id)
    record_external_rating(
        ref,
        ProviderRating(
            raw_score=Decimal(raw),
            raw_scale_min=Decimal("0"),
            raw_scale_max=Decimal("100"),
            vote_count=100,
            fetched_at=FETCHED_AT,
        ),
    )
    return ref


def test_csv_export_quotes_neutralizes_formulas_and_isolates(alice, bob, owner) -> None:
    assert Client().get("/api/v1/me/export/csv").status_code == 401
    tricky = create_manual_anime(
        actor=owner,
        title_display='=HYPERLINK("http://evil.invalid")',
        title_original="+titolo, con virgola",
        format=Anime.Format.TV,
        start_date=date(2024, 1, 1),
        episode_count=12,
        duration_minutes=24,
        genre_slugs=["romance"],
    )
    _add_external(tricky, "csv-ext-1")
    alice_user = get_user_model().objects.get(username="alice")
    bob_user = get_user_model().objects.get(username="bob")
    create_library_entry(
        alice_user,
        tricky.pk,
        status="COMPLETED",
        progress=12,
        score=Decimal("9.5"),
        favorite=True,
        priority="HIGH",
        started_on=date(2026, 1, 1),
        completed_on=date(2026, 1, 12),
        private_note="+1+1 nota, con virgola",
    )
    call(
        alice,
        "put",
        f"/api/v1/library/{tricky.pk}/tags",
        {"tagIds": [call(alice, "post", "/api/v1/tags", {"name": "@speciale"}).json()["id"]]},
    )
    call(
        alice,
        "put",
        f"/api/v1/library/{tricky.pk}/secondary-ratings",
        {"scores": {"plot": 8.5}},
    )
    call(
        alice,
        "put",
        f"/api/v1/library/{tricky.pk}/review",
        {"body": "-2+3 recensione", "spoiler": True, "visibility": "PRIVATE"},
    )
    secret = create_manual_anime(actor=owner, title_display="Segreto di Bob")
    create_library_entry(bob_user, secret.pk, private_note="Non deve uscire")

    response = alice.get("/api/v1/me/export/csv")
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/csv")
    assert response["Content-Disposition"] == 'attachment; filename="animerank-export.csv"'
    assert response["Cache-Control"] == "private, no-store"
    raw_text = response.content.decode("utf-8")
    assert "Segreto di Bob" not in raw_text
    assert "Non deve uscire" not in raw_text
    rows = list(csv.reader(io.StringIO(raw_text)))
    assert rows[0] == CSV_HEADERS
    assert len(rows) == 2
    record = dict(zip(rows[0], rows[1], strict=True))
    assert record["title"] == "'=HYPERLINK(\"http://evil.invalid\")"
    assert record["titleOriginal"].startswith("'+")
    assert record["privateNote"].startswith("'+")
    assert record["tags"] == "'@speciale"
    assert record["reviewBody"].startswith("'-")
    assert record["score"] == "9.5"
    assert record["progress"] == "12"
    assert record["favorite"] == "true"
    assert record["status"] == "COMPLETED"
    assert record["secondaryRatings"] == "plot=8.5"
    assert record["reviewSpoiler"] == "true"
    assert record["reviewVisibility"] == "PRIVATE"
    assert record["externalProvider"] == "fake"
    assert record["externalId"] == "csv-ext-1"
    assert record["format"] == "TV"
    assert record["year"] == "2024"


def test_json_preview_categories_commit_idempotent_and_isolation(
    alice, bob, owner
) -> None:
    a = create_manual_anime(
        actor=owner,
        title_display="Anime A",
        format=Anime.Format.TV,
        start_date=date(2021, 1, 1),
        genre_slugs=["romance"],
        episode_count=12,
    )
    _add_external(a, "json-ext-a", 85)
    c = create_manual_anime(
        actor=owner,
        title_display="Anime C",
        format=Anime.Format.TV,
        start_date=date(2022, 1, 1),
        episode_count=12,
    )
    create_manual_anime(actor=owner, title_display="Ambigua", start_date=date(2020, 1, 1))
    create_manual_anime(actor=owner, title_display="Ambigua", start_date=date(2021, 1, 1))
    alice_user = get_user_model().objects.get(username="alice")
    create_library_entry(
        alice_user,
        c.pk,
        status="WATCHING",
        progress=5,
        score=Decimal("8.0"),
        private_note="Nota locale",
    )

    new_entry = {
        "animeRef": {
            "internalId": 999,
            "externalRefs": [{"provider": "fake", "externalId": "json-ext-a"}],
        },
        "title": "Titolo non usato per il match",
        "titleOriginal": "",
        "format": "TV",
        "year": 2021,
        "status": "COMPLETED",
        "progress": 12,
        "score": 9.5,
        "startedOn": "2026-01-01",
        "completedOn": "2026-01-12",
        "favorite": True,
        "priority": "HIGH",
        "privateNote": "Nota import",
        "tags": [{"name": "slow burn", "color": "#ff0000", "spoiler": True}],
        "secondaryRatings": [{"criterionKey": "plot", "score": 8.5}],
        "review": {"body": "Bella recensione", "spoiler": True, "visibility": "PRIVATE"},
    }
    duplicate_entry = {
        "animeRef": {"internalId": c.pk, "externalRefs": []},
        "title": "Anime C",
        "format": "TV",
        "year": 2022,
        "status": "WATCHING",
        "progress": 5,
        "score": 8.0,
        "favorite": False,
        "priority": "NORMAL",
        "startedOn": None,
        "completedOn": None,
        "privateNote": "Nota locale",
        "tags": [],
        "secondaryRatings": [],
        "review": None,
    }
    conflict_entry = {
        **duplicate_entry,
        "score": 9.0,
        "progress": 6,
        "privateNote": "Nuova nota",
        "tags": [{"name": "comfort", "spoiler": False}],
        "secondaryRatings": [{"criterionKey": "characters", "score": 9.0}],
        "review": {"body": "Recensione overwrite", "spoiler": False, "visibility": "PRIVATE"},
    }
    unmatched_entry = {"title": "Titolo Inesistente", "status": "PLANNING"}
    ambiguous_entry = {"title": "Ambigua", "status": "PLANNING"}
    invalid_entry = {"title": "Anime C", "status": "FINITO"}
    payload = {
        "schemaVersion": 1,
        "entries": [
            new_entry,
            duplicate_entry,
            conflict_entry,
            unmatched_entry,
            ambiguous_entry,
            invalid_entry,
        ],
    }
    response = upload(alice, "export.json", json.dumps(payload))
    assert response.status_code == 201, response.content
    preview = response.json()
    job_id = preview["id"]
    assert preview["status"] == "PREVIEWED"
    assert preview["sourceFormat"] == "JSON"
    assert preview["filename"] == "export.json"
    assert preview["conflictStrategy"] == "keep_local"
    assert preview["counts"] == {
        "total": 6,
        "new": 1,
        "duplicates": 1,
        "conflicts": 1,
        "unmatched": 2,
        "invalid": 1,
    }
    categories = [(row["row"], row["category"]) for row in preview["rows"]]
    assert categories == [
        (1, "new"),
        (2, "duplicate"),
        (3, "conflict"),
        (4, "unmatched"),
        (5, "unmatched"),
        (6, "invalid"),
    ]
    assert preview["rows"][0]["animeId"] == a.pk
    assert "ambigua" in preview["rows"][4]["reason"].lower()
    assert preview["errors"] and preview["errors"][0]["row"] == 6
    # La preview non modifica i dati personali.
    assert UserAnime.objects.filter(user=alice_user).count() == 1
    entry_c = UserAnime.objects.get(user=alice_user, anime=c)
    assert entry_c.score_tenths == 80 and entry_c.private_note == "Nota locale"

    # Commit senza corpo JSON (payload opzionale) e poi idempotente.
    first_commit = alice.post(
        f"/api/v1/imports/{job_id}/commit",
        HTTP_X_CSRFTOKEN=csrf_token(alice),
    )
    assert first_commit.status_code == 200, first_commit.content
    result = first_commit.json()
    assert result["status"] == "COMMITTED"
    assert result["result"]["counts"] == {
        "created": 1,
        "updated": 0,
        "keptLocal": 1,
        "duplicates": 1,
        "skippedUnmatched": 2,
        "skippedInvalid": 1,
        "errors": 0,
    }
    assert result["result"]["errors"] == []
    assert result["result"]["committedAt"]

    entry_a = UserAnime.objects.get(user=alice_user, anime=a)
    assert entry_a.status == "COMPLETED"
    assert entry_a.progress == 12
    assert entry_a.score_tenths == 95
    assert entry_a.favorite is True
    assert entry_a.priority == "HIGH"
    assert entry_a.started_on == date(2026, 1, 1)
    assert entry_a.completed_on == date(2026, 1, 12)
    assert entry_a.private_note == "Nota import"
    tag = PersonalTag.objects.get(user=alice_user, normalized_name="slow burn")
    assert tag.color == "#FF0000" and tag.spoiler is True
    assert list(entry_a.tags.values_list("personal_tag__name", flat=True)) == ["slow burn"]
    assert UserAnimeRating.objects.get(user_anime=entry_a, criterion__key="plot").score_tenths == 85
    review = Review.objects.get(user_anime=entry_a)
    assert review.body == "Bella recensione" and review.spoiler is True
    # La riga in conflitto con strategia keep_local non ha modificato il record locale.
    entry_c.refresh_from_db()
    assert entry_c.score_tenths == 80 and entry_c.progress == 5
    assert entry_c.private_note == "Nota locale"
    assert not Review.objects.filter(user_anime=entry_c).exists()
    assert not PersonalTag.objects.filter(user=alice_user, normalized_name="comfort").exists()

    # Secondo commit: stesso resoconto, nessuna nuova scrittura.
    second_commit = call(alice, "post", f"/api/v1/imports/{job_id}/commit", {})
    assert second_commit.status_code == 200
    assert second_commit.json()["result"]["counts"] == result["result"]["counts"]
    assert UserAnime.objects.filter(user=alice_user).count() == 2

    # Reimport dello stesso file: nessun nuovo record, ora A e C risultano duplicati/conflitto.
    reupload = upload(alice, "export.json", json.dumps(payload))
    assert reupload.status_code == 201, reupload.content
    re_preview = reupload.json()
    assert re_preview["counts"]["new"] == 0
    assert re_preview["counts"]["duplicates"] == 2
    assert re_preview["counts"]["conflicts"] == 1
    re_commit = call(alice, "post", f"/api/v1/imports/{re_preview['id']}/commit", {})
    assert re_commit.status_code == 200
    assert re_commit.json()["result"]["counts"]["created"] == 0
    assert re_commit.json()["result"]["counts"]["keptLocal"] == 1
    assert UserAnime.objects.filter(user=alice_user).count() == 2

    # Isolamento: Bob non vede né conferma il job di Alice.
    assert bob.get(f"/api/v1/imports/{job_id}").status_code == 404
    assert call(bob, "post", f"/api/v1/imports/{job_id}/commit", {}).status_code == 404
    assert bob.get(f"/api/v1/imports/{re_preview['id']}").status_code == 404
    # GET del proprio job.
    own_get = alice.get(f"/api/v1/imports/{job_id}")
    assert own_get.status_code == 200
    assert own_get.json()["status"] == "COMMITTED"


def test_csv_import_conflict_strategies_manual_resolutions_and_field_validation(
    alice, owner
) -> None:
    c = create_manual_anime(
        actor=owner,
        title_display="Anime CSV",
        format=Anime.Format.TV,
        start_date=date(2022, 1, 1),
        episode_count=12,
    )
    _add_external(c, "csv-import-c")
    create_manual_anime(
        actor=owner,
        title_display="Solo Catalogo",
        format=Anime.Format.MOVIE,
        start_date=date(2020, 1, 1),
    )
    alice_user = get_user_model().objects.get(username="alice")
    create_library_entry(
        alice_user,
        c.pk,
        status="PLANNING",
        progress=1,
        score=Decimal("6.0"),
        private_note="Nota originale",
    )

    header = [
        "title",
        "status",
        "progress",
        "score",
        "favorite",
        "priority",
        "startedOn",
        "completedOn",
        "privateNote",
        "tags",
        "secondaryRatings",
        "reviewBody",
        "reviewSpoiler",
        "reviewVisibility",
        "externalProvider",
        "externalId",
        "format",
        "year",
    ]
    conflict_row = [
        "Anime CSV",
        "COMPLETED",
        "12",
        "9.5",
        "true",
        "HIGH",
        "2026-02-01",
        "2026-02-12",
        "CSV nota",
        "comfort;slow burn",
        "plot=8.5;characters=9.0",
        "Recensione CSV",
        "true",
        "FRIENDS",
        "fake",
        "csv-import-c",
        "TV",
        "2022",
    ]
    new_row = [
        "Solo Catalogo",
        "WATCHING",
        "2",
        "8.0",
        "false",
        "NORMAL",
        "",
        "",
        "",
        "",
        "",
        "",
        "false",
        "",
        "",
        "",
        "movie",
        "2020",
    ]
    invalid_score_row = [
        "Anime CSV",
        "COMPLETED",
        "12",
        "9.55",
        "false",
        "NORMAL",
        "",
        "",
        "",
        "",
        "",
        "",
        "false",
        "",
        "",
        "",
        "TV",
        "2022",
    ]

    def csv_line(values: list[str]) -> str:
        out = io.StringIO()
        csv.writer(out, lineterminator="").writerow(values)
        return out.getvalue()

    csv_text = "\n".join(
        [csv_line(header), csv_line(conflict_row), csv_line(new_row), csv_line(invalid_score_row)]
    ) + "\n"

    preview_response = upload(alice, "lista.csv", csv_text, "manual")
    assert preview_response.status_code == 201, preview_response.content
    preview = preview_response.json()
    assert preview["sourceFormat"] == "CSV"
    assert preview["conflictStrategy"] == "manual"
    assert preview["counts"] == {
        "total": 3,
        "new": 1,
        "duplicates": 0,
        "conflicts": 1,
        "unmatched": 0,
        "invalid": 1,
    }
    conflict_row_out = preview["rows"][0]
    assert conflict_row_out["category"] == "conflict"
    assert "score_tenths" in conflict_row_out["differences"]
    assert conflict_row_out["existingVersion"] == 1

    # Manuale senza risoluzione: conserva locale.
    keep_commit = call(
        alice,
        "post",
        f"/api/v1/imports/{preview['id']}/commit",
        {"resolutions": {}},
    )
    assert keep_commit.status_code == 200, keep_commit.content
    counts = keep_commit.json()["result"]["counts"]
    assert counts["created"] == 1
    assert counts["updated"] == 0
    assert counts["keptLocal"] == 1
    assert counts["errors"] == 0
    c_entry = UserAnime.objects.get(user=alice_user, anime=c)
    assert c_entry.status == "PLANNING" and c_entry.score_tenths == 60
    new_entry = UserAnime.objects.get(user=alice_user, anime__title_display="Solo Catalogo")
    assert new_entry.status == "WATCHING"
    assert new_entry.progress == 2 and new_entry.score_tenths == 80

    # Nuova anteprima manuale con risoluzione overwrite per la riga in conflitto.
    preview2 = upload(alice, "lista.csv", csv_text, "manual").json()
    assert preview2["counts"]["conflicts"] == 1 and preview2["counts"]["new"] == 0
    assert preview2["counts"]["duplicates"] == 1
    row_number = preview2["rows"][0]["row"]
    overwrite_commit = call(
        alice,
        "post",
        f"/api/v1/imports/{preview2['id']}/commit",
        {"resolutions": {str(row_number): "overwrite"}},
    )
    assert overwrite_commit.status_code == 200, overwrite_commit.content
    assert overwrite_commit.json()["result"]["counts"] == {
        "created": 0,
        "updated": 1,
        "keptLocal": 0,
        "duplicates": 1,
        "skippedUnmatched": 0,
        "skippedInvalid": 1,
        "errors": 0,
    }
    c_entry.refresh_from_db()
    assert c_entry.status == "COMPLETED"
    assert c_entry.progress == 12
    assert c_entry.score_tenths == 95
    assert c_entry.favorite is True
    assert c_entry.priority == "HIGH"
    assert c_entry.started_on == date(2026, 2, 1)
    assert c_entry.completed_on == date(2026, 2, 12)
    assert c_entry.private_note == "CSV nota"
    assert sorted(c_entry.tags.values_list("personal_tag__name", flat=True)) == [
        "comfort",
        "slow burn",
    ]
    ratings = dict(c_entry.secondary_ratings.values_list("criterion__key", "score_tenths"))
    assert ratings == {"plot": 85, "characters": 90}
    review = Review.objects.get(user_anime=c_entry)
    assert review.body == "Recensione CSV" and review.spoiler is True
    assert review.visibility == "FRIENDS"

    # Strategia overwrite con CSV parziale: aggiorna solo i campi presenti e preserva il resto.
    partial_csv = "title,status,score\nAnime CSV,PAUSED,7.5\n"
    preview3 = upload(alice, "parziale.csv", partial_csv, "overwrite").json()
    assert preview3["counts"]["conflicts"] == 1
    conflict_fields = preview3["rows"][0]["differences"]
    assert set(conflict_fields) == {"status", "score_tenths"}
    commit3 = call(alice, "post", f"/api/v1/imports/{preview3['id']}/commit", {})
    assert commit3.status_code == 200, commit3.content
    assert commit3.json()["result"]["counts"]["updated"] == 1
    c_entry.refresh_from_db()
    assert c_entry.status == "PAUSED" and c_entry.score_tenths == 75
    assert c_entry.progress == 12 and c_entry.private_note == "CSV nota"
    assert c_entry.favorite is True and c_entry.priority == "HIGH"
    assert c_entry.started_on == date(2026, 2, 1)
    # Tag, voti secondari e recensione non presenti nel CSV parziale restano invariati.
    assert c_entry.tags.count() == 2
    assert c_entry.secondary_ratings.count() == 2
    assert Review.objects.filter(user_anime=c_entry).exists()

    # Risoluzione manuale non valida: errore per riga, nessuna modifica.
    preview4 = upload(alice, "lista.csv", csv_text, "manual").json()
    bad_commit = call(
        alice,
        "post",
        f"/api/v1/imports/{preview4['id']}/commit",
        {"resolutions": {str(preview4["rows"][0]["row"]): "boh"}},
    )
    assert bad_commit.status_code == 200
    result = bad_commit.json()["result"]
    assert result["counts"]["errors"] == 1
    assert result["counts"]["keptLocal"] == 0 and result["counts"]["updated"] == 0
    assert result["errors"][0]["row"] == preview4["rows"][0]["row"]
    c_entry.refresh_from_db()
    assert c_entry.private_note == "CSV nota" and c_entry.status == "PAUSED"


def test_json_export_roundtrip_restores_entry_and_reimport_does_not_duplicate(
    alice, owner
) -> None:
    anime = create_manual_anime(
        actor=owner,
        title_display="Roundtrip Anime",
        title_original="Raundo",
        format=Anime.Format.TV,
        start_date=date(2023, 4, 1),
        episode_count=12,
        duration_minutes=24,
        genre_slugs=["romance"],
    )
    _add_external(anime, "roundtrip-ext", 88)
    alice_user = get_user_model().objects.get(username="alice")
    create_library_entry(
        alice_user,
        anime.pk,
        status="COMPLETED",
        progress=12,
        score=Decimal("9.0"),
        favorite=True,
        priority="HIGH",
        started_on=date(2026, 3, 1),
        completed_on=date(2026, 3, 12),
        private_note="Nota roundtrip",
    )
    tag = call(alice, "post", "/api/v1/tags", {"name": "comfort", "color": "#123456"}).json()
    call(alice, "put", f"/api/v1/library/{anime.pk}/tags", {"tagIds": [tag["id"]]})
    call(
        alice,
        "put",
        f"/api/v1/library/{anime.pk}/secondary-ratings",
        {"scores": {"plot": 8.5, "characters": 9.0}},
    )
    call(
        alice,
        "put",
        f"/api/v1/library/{anime.pk}/review",
        {"body": "Recensione roundtrip", "spoiler": False, "visibility": "PRIVATE"},
    )
    exported = alice.get("/api/v1/me/export").json()
    exported_entry = exported["entries"][0]
    assert exported_entry["format"] == "TV" and exported_entry["year"] == 2023

    # Cancella il record personale (catalogo e tag restano) e reimporta l'export.
    delete_library_entry(alice_user, anime.pk)
    assert UserAnime.objects.filter(user=alice_user).count() == 0
    preview = upload(alice, "animerank-export.json", json.dumps(exported)).json()
    assert preview["counts"]["new"] == 1
    commit = call(alice, "post", f"/api/v1/imports/{preview['id']}/commit", {}).json()
    assert commit["result"]["counts"]["created"] == 1
    restored = UserAnime.objects.get(user=alice_user, anime=anime)
    assert restored.status == "COMPLETED"
    assert restored.progress == 12
    assert restored.score_tenths == 90
    assert restored.favorite is True
    assert restored.priority == "HIGH"
    assert restored.started_on == date(2026, 3, 1)
    assert restored.completed_on == date(2026, 3, 12)
    assert restored.private_note == "Nota roundtrip"
    assert list(restored.tags.values_list("personal_tag__name", flat=True)) == ["comfort"]
    assert dict(restored.secondary_ratings.values_list("criterion__key", "score_tenths")) == {
        "plot": 85,
        "characters": 90,
    }
    assert Review.objects.get(user_anime=restored).body == "Recensione roundtrip"

    again = upload(alice, "animerank-export.json", json.dumps(exported)).json()
    assert again["counts"]["duplicates"] == 1
    assert again["counts"]["new"] == 0 and again["counts"]["conflicts"] == 0
    call(alice, "post", f"/api/v1/imports/{again['id']}/commit", {})
    assert UserAnime.objects.filter(user=alice_user).count() == 1


def test_import_file_validation_csrf_cleanup_and_commit_errors(alice, bob) -> None:
    # Upload richiede autenticazione e CSRF.
    uploaded = SimpleUploadedFile("x.csv", b"title\nAnime\n", content_type="text/csv")
    assert Client().post("/api/v1/imports/preview", data={"file": uploaded}).status_code == 401
    no_csrf = upload(alice, "x.csv", "title\nAnime\n", csrf=False)
    assert no_csrf.status_code == 403

    bad_uploads = [
        ("empty.csv", b"", "keep_local"),
        ("nul.csv", b"title\x00\nAnime\n", "keep_local"),
        ("bin.csv", b"\xff\xfe\x00bad", "keep_local"),
        ("no-title.csv", "nome,status\nAnime,PLANNING\n", "keep_local"),
        ("bad.json", "{non json", "keep_local"),
        ("schema.json", json.dumps({"schemaVersion": 2, "entries": []}), "keep_local"),
        ("entries.json", json.dumps({"schemaVersion": 1, "entries": {}}), "keep_local"),
        ("toolarge.csv", b"title\n" + b"x" * (MAX_IMPORT_BYTES + 1), "keep_local"),
        (
            "lista.csv",
            "title,status\nAnime,PLANNING\n",
            "strategia-ignota",
        ),
    ]
    for filename, content, strategy in bad_uploads:
        response = upload(alice, filename, content, strategy)
        assert response.status_code == 400, (filename, response.status_code, response.content)
        assert response.json()["error"]["code"] == "VALIDATION_ERROR"

    # Errore di riga al commit (progress oltre il totale noto) isolato con savepoint.
    owner = make_user("owner3", superuser=True)
    anime = create_manual_anime(actor=owner, title_display="Limite Episodi", episode_count=2)
    alice_user = get_user_model().objects.get(username="alice")
    assert Anime.objects.filter(pk=anime.pk).exists()
    payload = {
        "schemaVersion": 1,
        "entries": [
            {
                "title": "Limite Episodi",
                "status": "WATCHING",
                "progress": 5,
                "score": 8.0,
            }
        ],
    }
    job = create_import_preview(
        alice_user,
        filename="limite.json",
        content=json.dumps(payload).encode(),
        conflict_strategy="keep_local",
    )
    assert job.counts["new"] == 1
    assert job.preview_data["rows"][0]["fields"]["progress"] == 5
    # Rende la riga in conflitto con un record locale per testare errore in overwrite.
    create_library_entry(alice_user, anime.pk, progress=1)
    job2 = create_import_preview(
        alice_user,
        filename="limite.json",
        content=json.dumps(payload).encode(),
        conflict_strategy="overwrite",
    )
    assert job2.counts["conflicts"] == 1
    commit = call(alice, "post", f"/api/v1/imports/{job2.pk}/commit", {})
    assert commit.status_code == 200, commit.content
    result = commit.json()["result"]
    assert result["counts"]["errors"] == 1
    assert result["counts"]["updated"] == 0
    assert result["errors"][0]["message"]
    entry = UserAnime.objects.get(user=alice_user, anime=anime)
    assert entry.progress == 1
    assert entry.version == 1

    # Job non trovato e job di altri.
    assert bob.get(f"/api/v1/imports/{job.pk}").status_code == 404
    assert bob.get("/api/v1/imports/999999").status_code == 404

    # Cleanup: elimina job vecchi, retention minima 1 ora.
    ImportJob.objects.filter(pk=job.pk).update(created_at=datetime(2020, 1, 1, tzinfo=UTC))
    out = io.StringIO()
    call_command("cleanup_import_jobs", "--retention-hours", "24", stdout=out)
    assert "Job di importazione eliminati: 1" in out.getvalue()
    assert not ImportJob.objects.filter(pk=job.pk).exists()
    assert ImportJob.objects.filter(pk=job2.pk).exists()
    err = io.StringIO()
    call_command("cleanup_import_jobs", "--retention-hours", "0", stderr=err)
    assert "retention minima" in err.getvalue()

    # Validazione diretta file vuoto.
    with pytest.raises(ImportValidationError):
        create_import_preview(alice_user, filename="vuoto.csv", content=b"")
