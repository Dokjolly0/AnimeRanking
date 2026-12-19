"""Test v0.3: statistiche avanzate, attività mensile timezone-aware e cleanup."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from decimal import Decimal
from io import StringIO

import pytest
from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client

from apps.catalog.models import Anime
from apps.catalog.providers.base import ProviderRating
from apps.catalog.services import (
    create_manual_anime,
    link_external_ref,
    record_external_rating,
)
from apps.library.models import UserActivity
from apps.library.services import create_library_entry, update_library_entry
from apps.stats.services import effective_timezone

pytestmark = pytest.mark.django_db

PASSWORD = "Str0ng-Passw0rd!2026"
HEADLESS = "/api/v1/auth/browser/v1"
FETCHED_AT = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)


def make_user(username: str, *, superuser: bool = False, tz: str = "UTC"):
    User = get_user_model()
    email = f"{username}@example.com"
    if superuser:
        user = User.objects.create_superuser(username=username, email=email, password=PASSWORD)
    else:
        user = User.objects.create_user(username=username, email=email, password=PASSWORD)
    user.timezone = tz
    user.save(update_fields=["timezone"])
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


def _external(anime: Anime, raw: int, *, provider: str = "fake") -> None:
    ref = link_external_ref(anime=anime, provider=provider, external_id=f"stats-{anime.pk}")
    record_external_rating(
        ref,
        ProviderRating(
            raw_score=Decimal(raw),
            raw_scale_min=Decimal("0"),
            raw_scale_max=Decimal("100"),
            vote_count=200,
            fetched_at=FETCHED_AT,
        ),
    )


def test_advanced_stats_comparison_genres_completion_and_timezone(owner=None) -> None:
    owner = make_user("owner", superuser=True)
    alice = make_user("alice", tz="Europe/Rome")
    client = logged_client("alice")

    def anime(title: str, **kwargs) -> Anime:
        return create_manual_anime(actor=owner, title_display=title, **kwargs)

    a1 = anime(
        "Stat Romance Uno",
        genre_slugs=["romance", "comedy"],
        episode_count=12,
        duration_minutes=24,
    )
    a2 = anime(
        "Stat Romance Due",
        genre_slugs=["romance", "drama"],
        episode_count=11,
        duration_minutes=24,
    )
    a3 = anime("Stat Romance Tre", genre_slugs=["romance"], duration_minutes=None)
    a4 = anime("Stat Azione", genre_slugs=["action"], format=Anime.Format.MOVIE)
    for obj, raw in ((a1, 85), (a2, 92), (a3, 80)):
        _external(obj, raw)

    create_library_entry(
        alice,
        a1.pk,
        status="COMPLETED",
        progress=12,
        score=Decimal("9.5"),
        started_on=date(2026, 10, 1),
        completed_on=date(2026, 10, 11),
    )
    create_library_entry(
        alice,
        a2.pk,
        status="COMPLETED",
        progress=11,
        score=Decimal("9.0"),
        started_on=date(2026, 10, 1),
        completed_on=date(2026, 10, 21),
    )
    create_library_entry(alice, a3.pk, status="WATCHING", progress=2, score=Decimal("8.0"))
    create_library_entry(alice, a4.pk, status="WATCHING", progress=3, score=Decimal("7.0"))

    response = client.get("/api/v1/stats/me")
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["timezone"] == "Europe/Rome"
    assert body["episodesWatched"] == 28
    assert body["estimatedMinutes"] == 552
    assert body["entriesWithoutDuration"] == 2
    assert body["averageScore"] == 8.38

    # Generi qualificati (>=3 valutati): solo Romance; gli altri restano in genrePreferences.
    qualified = body["qualifiedGenrePreferences"]
    assert [row["genre"]["slug"] for row in qualified] == ["romance"]
    assert qualified[0]["ratedCount"] == 3
    assert qualified[0]["averageScore"] == 8.83
    assert any(row["genre"]["slug"] == "comedy" for row in body["genrePreferences"])

    most_watched = body["mostWatchedGenre"]
    assert most_watched["genre"]["slug"] == "romance"
    assert most_watched["completedCount"] == 2

    # Confronto community: +1.0 (Uno), 0.0 (Tre), -0.2 (Due).
    comparison = body["communityComparison"]
    assert comparison["comparedCount"] == 3
    assert comparison["aboveCount"] == 1
    assert comparison["belowCount"] == 1
    assert comparison["equalCount"] == 1
    assert comparison["averageDifference"] == 0.27
    assert [item["title"] for item in comparison["items"]] == [
        "Stat Romance Uno",
        "Stat Romance Tre",
        "Stat Romance Due",
    ]
    assert comparison["items"][0] == {
        "animeId": a1.pk,
        "title": "Stat Romance Uno",
        "personalScore": 9.5,
        "externalScore": 8.5,
        "externalProvider": "fake",
        "difference": 1.0,
    }
    assert comparison["items"][2]["difference"] == -0.2

    # Tempo medio di completamento: (10 + 20) / 2 = 15 giorni.
    assert body["completionSamples"] == 2
    assert body["averageCompletionDays"] == 15.0
    assert len(body["monthlyActivity"]) == 12

    # Isolamento: un altro utente non vede nulla dei dati di Alice.
    make_user("bob")
    bob_body = logged_client("bob").get("/api/v1/stats/me").json()
    assert bob_body["counts"]["total"] == 0
    assert bob_body["communityComparison"]["comparedCount"] == 0
    assert bob_body["communityComparison"]["averageDifference"] is None
    assert bob_body["mostWatchedGenre"] is None
    assert bob_body["averageCompletionDays"] is None
    assert bob_body["qualifiedGenrePreferences"] == []
    assert all(
        bucket["completions"] == 0 and bucket["statusChanges"] == 0
        for bucket in bob_body["monthlyActivity"]
    )


def test_monthly_activity_uses_user_timezone_and_cleanup(monkeypatch) -> None:
    owner = make_user("owner", superuser=True)
    alice = make_user("alice", tz="Europe/Rome")
    client = logged_client("alice")
    fixed_now = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
    monkeypatch.setattr("apps.stats.services.timezone.now", lambda: fixed_now)

    first = create_manual_anime(actor=owner, title_display="Attività Uno")
    second = create_manual_anime(actor=owner, title_display="Attività Due")
    entry, _ = create_library_entry(alice, first.pk, status="PLANNING")
    entry = update_library_entry(alice, first.pk, version=entry.version, status="WATCHING")
    update_library_entry(alice, first.pk, version=entry.version, status="COMPLETED")
    create_library_entry(alice, second.pk, status="COMPLETED")

    events = list(UserActivity.objects.filter(user=alice).order_by("id"))
    assert [event.event_type for event in events] == [
        "CREATED",
        "STATUS_CHANGED",
        "STATUS_CHANGED",
        "CREATED",
    ]
    # created(PLANNING): novembre (non conta come completamento);
    # status WATCHING: 15 gennaio 2026;
    # status COMPLETED: 2026-11-30 23:30 UTC = 1 dicembre 00:30 a Roma;
    # created(COMPLETED): 2 dicembre 2026.
    stamps = [
        datetime(2026, 11, 10, 9, 0, tzinfo=UTC),
        datetime(2026, 1, 15, 10, 0, tzinfo=UTC),
        datetime(2026, 11, 30, 23, 30, tzinfo=UTC),
        datetime(2026, 12, 2, 10, 0, tzinfo=UTC),
    ]
    for event, stamp in zip(events, stamps, strict=True):
        UserActivity.objects.filter(pk=event.pk).update(created_at=stamp)
    # Evento fuori dalla finestra di 12 mesi: non deve comparire.
    old_event = UserActivity.objects.create(
        user=alice,
        anime=first,
        event_type="STATUS_CHANGED",
        payload_minimal={"from": "PLANNING", "to": "COMPLETED"},
    )
    UserActivity.objects.filter(pk=old_event.pk).update(
        created_at=datetime(2025, 12, 31, 10, 0, tzinfo=UTC)
    )

    body = client.get("/api/v1/stats/me").json()
    buckets = {row["month"]: row for row in body["monthlyActivity"]}
    assert list(buckets) == [f"2026-{month:02d}" for month in range(1, 13)]
    assert buckets["2026-01"] == {"month": "2026-01", "completions": 0, "statusChanges": 1}
    assert buckets["2026-11"] == {"month": "2026-11", "completions": 0, "statusChanges": 0}
    assert buckets["2026-12"] == {"month": "2026-12", "completions": 2, "statusChanges": 1}

    # Cambiando timezone a UTC, l'evento delle 23:30 UTC del 30/11 ricade in novembre.
    alice.timezone = "UTC"
    alice.save(update_fields=["timezone"])
    utc_body = client.get("/api/v1/stats/me").json()
    utc_buckets = {row["month"]: row for row in utc_body["monthlyActivity"]}
    assert utc_buckets["2026-11"] == {"month": "2026-11", "completions": 1, "statusChanges": 1}
    assert utc_buckets["2026-12"] == {"month": "2026-12", "completions": 1, "statusChanges": 0}
    assert utc_body["timezone"] == "UTC"

    # Timezone non valida: fallback UTC.
    alice.timezone = "Mars/Olympus"
    assert effective_timezone(alice).key == "UTC"

    # Cleanup: elimina solo gli eventi oltre la retention richiesta.
    old = UserActivity.objects.create(user=alice, event_type="DELETED", payload_minimal={})
    UserActivity.objects.filter(pk=old.pk).update(created_at=datetime(2020, 1, 1, tzinfo=UTC))
    out = StringIO()
    call_command("cleanup_user_activity", "--retention-days", "30", stdout=out)
    # Al 15/12/2026 con retention 30 giorni: eliminati 10/11, 15/01, 31/12/2025 e 2020.
    assert "Eventi di attività eliminati: 4" in out.getvalue()
    assert not UserActivity.objects.filter(pk=old.pk).exists()
    assert UserActivity.objects.filter(user=alice).count() == 2
    # Retention sotto il minimo: rifiutata senza cancellazioni.
    err = StringIO()
    call_command("cleanup_user_activity", "--retention-days", "5", stderr=err)
    assert "retention minima" in err.getvalue()
    assert UserActivity.objects.filter(user=alice).count() == 2
