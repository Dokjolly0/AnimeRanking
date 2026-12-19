from __future__ import annotations

import json
import uuid
from datetime import timedelta

import pytest
from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client, override_settings
from django.utils import timezone

from apps.accounts.models import RateLimitCounter
from apps.accounts.throttling import parse_rate
from apps.catalog.services import create_manual_anime
from apps.library.models import IdempotencyKey

pytestmark = pytest.mark.django_db

PASSWORD = "Str0ng-Passw0rd!2026"
HEADLESS = "/api/v1/auth/browser/v1"
WRONG_PASSWORD = "Wrong-Password-That-Is-Not-Valid-999"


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


def login_attempt(client: Client, username: str, password: str = PASSWORD):
    return client.post(
        f"{HEADLESS}/auth/login",
        data=json.dumps({"username": username, "password": password}),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=csrf_token(client),
    )


def logged_client(username: str) -> Client:
    client = Client(enforce_csrf_checks=True)
    response = login_attempt(client, username)
    assert response.status_code == 200, response.content
    return client


def put_anime(client: Client, anime_id: int):
    return client.put(
        f"/api/v1/library/{anime_id}",
        data=json.dumps({}),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=csrf_token(client),
    )


def test_parse_rate_accepts_supported_periods() -> None:
    assert parse_rate("120/min") == (120, 60)
    assert parse_rate("10/hour") == (10, 3600)
    assert parse_rate("5/s") == (5, 1)
    for invalid in ("", "0/min", "abc/min", "5/anno", "10"):
        with pytest.raises(ValueError):
            parse_rate(invalid)


def test_login_lockout_after_five_failures_returns_429_with_retry_after() -> None:
    make_user("locked_user")
    make_user("other_user")
    client = Client(enforce_csrf_checks=True)

    for attempt in range(5):
        response = login_attempt(client, "locked_user", WRONG_PASSWORD)
        assert response.status_code != 200, f"tentativo {attempt + 1} non respinto"
        assert client.get("/api/v1/me").status_code == 401

    # Sesto tentativo, anche con la password corretta: lockout 429 JSON.
    locked = login_attempt(client, "locked_user", PASSWORD)
    assert locked.status_code == 429, locked.content
    assert int(locked["Retry-After"]) > 0
    assert locked["Cache-Control"] == "no-store"
    payload = locked.json()
    assert payload["error"]["code"] == "RATE_LIMITED"
    assert payload["error"]["details"]["retryAfter"] == int(locked["Retry-After"])
    assert payload["error"]["requestId"]
    assert client.get("/api/v1/me").status_code == 401

    # Il lockout è per coppia username+IP: un altro utente dallo stesso IP accede.
    other_client = Client(enforce_csrf_checks=True)
    assert login_attempt(other_client, "other_user", PASSWORD).status_code == 200


@override_settings(RATE_LIMIT_RATES={"user": "2/min", "export": "1/hour"})
def test_mutating_api_throttle_is_db_backed_per_user_and_keeps_safe_methods() -> None:
    owner = make_user("owner", superuser=True)
    user = make_user("writer")
    make_user("other_writer")
    anime = create_manual_anime(actor=owner, title_display="Anime Throttle")
    client = logged_client("writer")

    first = put_anime(client, anime.pk)
    assert first.status_code == 201, first.content
    second = put_anime(client, anime.pk)
    assert second.status_code == 200

    # I contatori sono nel database, per utente e scope.
    counter = RateLimitCounter.objects.get(scope="user", subject=f"user:{user.pk}")
    assert counter.count == 2

    third = put_anime(client, anime.pk)
    assert third.status_code == 429, third.content
    assert int(third["Retry-After"]) >= 1
    assert third.json()["error"]["code"] == "RATE_LIMITED"
    assert third.json()["error"]["requestId"]
    assert RateLimitCounter.objects.get(pk=counter.pk).count == 2

    # I metodi safe (GET) non vengono conteggiati né bloccati.
    assert client.get("/api/v1/library").status_code == 200
    assert client.get("/api/v1/dashboard").status_code == 200

    # Un altro utente ha il proprio contatore, indipendente.
    other_client = logged_client("other_writer")
    other_put = put_anime(other_client, anime.pk)
    assert other_put.status_code == 201
    assert (
        RateLimitCounter.objects.get(
            scope="user", subject=f"user:{make_email_user_id('other_writer')}"
        ).count
        == 1
    )


def make_email_user_id(username: str) -> int:
    return get_user_model().objects.get(username=username).pk


@override_settings(RATE_LIMIT_RATES={"user": "1000/min", "export": "1/hour"})
def test_export_endpoint_has_dedicated_hourly_limit() -> None:
    make_user("exporter")
    make_user("second_exporter")
    client = logged_client("exporter")

    first = client.get("/api/v1/me/export")
    assert first.status_code == 200
    second = client.get("/api/v1/me/export")
    assert second.status_code == 429, second.content
    assert int(second["Retry-After"]) >= 1
    assert second.json()["error"]["code"] == "RATE_LIMITED"
    # Il limite export è separato: le letture normali restano disponibili.
    assert client.get("/api/v1/me").status_code == 200

    other = logged_client("second_exporter")
    assert other.get("/api/v1/me/export").status_code == 200


def test_cleanup_commands_remove_only_expired_rows() -> None:
    user = make_user("cleaner")
    now = timezone.now()
    expired_key = IdempotencyKey.objects.create(
        user=user,
        action_key=str(uuid.uuid4()),
        request_hash="h" * 64,
        expires_at=now - timedelta(minutes=1),
    )
    live_key = IdempotencyKey.objects.create(
        user=user,
        action_key=str(uuid.uuid4()),
        request_hash="h" * 64,
        expires_at=now + timedelta(hours=2),
    )
    call_command("cleanup_idempotency_keys")
    assert not IdempotencyKey.objects.filter(pk=expired_key.pk).exists()
    assert IdempotencyKey.objects.filter(pk=live_key.pk).exists()

    old_counter = RateLimitCounter.objects.create(
        scope="user", subject="user:1", window_start=now - timedelta(hours=30), count=3
    )
    recent_counter = RateLimitCounter.objects.create(
        scope="user", subject="user:2", window_start=now - timedelta(hours=2), count=1
    )
    call_command("cleanup_rate_limits")
    assert not RateLimitCounter.objects.filter(pk=old_counter.pk).exists()
    assert RateLimitCounter.objects.filter(pk=recent_counter.pk).exists()

    call_command("cleanup_rate_limits", "--retention-hours", "1")
    assert not RateLimitCounter.objects.filter(pk=recent_counter.pk).exists()
