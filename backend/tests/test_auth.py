from __future__ import annotations

import json

import pytest
from allauth.account import signals as account_signals
from allauth.account.models import EmailAddress
from allauth.mfa.models import Authenticator
from allauth.mfa.totp.internal.auth import (
    format_hotp_value,
    hotp_value,
    yield_hotp_counters_from_time,
)
from allauth.usersessions.models import UserSession
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client

pytestmark = pytest.mark.django_db

PASSWORD = "Str0ng-Passw0rd!2026"
HEADLESS = "/api/v1/auth/browser/v1"


def make_user(
    username: str = "user",
    *,
    superuser: bool = False,
    staff: bool = False,
    verified_email: bool = True,
):
    User = get_user_model()
    email = f"{username}@example.com"
    if superuser:
        user = User.objects.create_superuser(username=username, email=email, password=PASSWORD)
    else:
        user = User.objects.create_user(username=username, email=email, password=PASSWORD)
        if staff:
            user.is_staff = True
            user.save(update_fields=["is_staff"])
    if verified_email:
        EmailAddress.objects.update_or_create(
            user=user, email=email, defaults={"primary": True, "verified": True}
        )
    return user


def csrf_token(client: Client) -> str:
    response = client.get("/api/v1/auth/csrf")
    assert response.status_code == 200
    token = response.json()["csrfToken"]
    assert token
    return token


def post_json(client: Client, path: str, payload: dict | None = None, *, csrf: bool = True):
    headers = {}
    if csrf:
        headers["HTTP_X_CSRFTOKEN"] = csrf_token(client)
    return client.post(
        path,
        data=json.dumps(payload or {}),
        content_type="application/json",
        **headers,
    )


def current_totp(secret: str) -> str:
    counter = next(yield_hotp_counters_from_time())
    return format_hotp_value(hotp_value(secret, counter))


def headless_login(client: Client, username: str, *, password: str = PASSWORD):
    return post_json(
        client,
        f"{HEADLESS}/auth/login",
        {"username": username, "password": password},
    )


def enroll_totp(client: Client) -> str:
    """Il client deve essere già autenticato. Ritorna il secret TOTP."""
    response = client.get(f"{HEADLESS}/account/authenticators/totp")
    assert response.status_code == 404, response.content
    secret = response.json()["meta"]["secret"]
    assert response.json()["meta"]["totp_url"].startswith("otpauth://totp/")
    activation = post_json(
        client,
        f"{HEADLESS}/account/authenticators/totp",
        {"code": current_totp(secret)},
    )
    assert activation.status_code == 200, activation.content
    assert activation.json()["data"]["type"] == "totp"
    return secret


def test_csrf_endpoint_sets_cookie_and_returns_token() -> None:
    client = Client(enforce_csrf_checks=True)
    response = client.get("/api/v1/auth/csrf")
    assert response.status_code == 200
    assert response.json()["csrfToken"]
    assert "csrftoken" in response.cookies


def test_me_requires_authentication() -> None:
    client = Client()
    response = client.get("/api/v1/me")
    assert response.status_code == 401


def test_login_requires_csrf_and_creates_db_session() -> None:
    make_user("alice")
    client = Client(enforce_csrf_checks=True)

    # Senza CSRF la mutazione viene respinta e non autentica.
    response = post_json(
        client,
        f"{HEADLESS}/auth/login",
        {"username": "alice", "password": PASSWORD},
        csrf=False,
    )
    assert response.status_code == 403
    assert client.get("/api/v1/me").status_code == 401

    response = headless_login(client, "alice")
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["meta"]["is_authenticated"] is True
    assert body["data"]["user"]["username"] == "alice"
    assert "sessionid" in response.cookies
    assert response.cookies["sessionid"].get("httponly") is True

    me = client.get("/api/v1/me")
    assert me.status_code == 200
    assert me.json() == {
        "id": UserSession.objects.get().user_id,
        "username": "alice",
        "displayName": "alice",
        "email": "alice@example.com",
        "roleLabel": "User",
        "status": "ACTIVE",
        "locale": "it",
        "timezone": "UTC",
        "canInvite": False,
    }
    assert UserSession.objects.filter(user__username="alice").count() == 1


def test_public_signup_is_closed() -> None:
    client = Client(enforce_csrf_checks=True)
    config = client.get(f"{HEADLESS}/config")
    assert config.status_code == 200
    assert config.json()["data"]["account"]["is_open_for_signup"] is False


def test_logout_current_session_requires_csrf_and_preserves_other_devices() -> None:
    make_user("alice")
    device_a = Client(enforce_csrf_checks=True)
    device_b = Client(enforce_csrf_checks=True)
    assert headless_login(device_a, "alice").status_code == 200
    assert headless_login(device_b, "alice").status_code == 200
    assert UserSession.objects.count() == 2

    # Senza CSRF: 403, sessione ancora valida.
    forbidden = post_json(device_a, "/api/v1/auth/logout", {}, csrf=False)
    assert forbidden.status_code == 403
    assert device_a.get("/api/v1/me").status_code == 200

    logout = post_json(device_a, "/api/v1/auth/logout", {})
    assert logout.status_code == 200
    assert device_a.get("/api/v1/me").status_code == 401
    # L'altro dispositivo resta autenticato.
    assert device_b.get("/api/v1/me").status_code == 200
    assert UserSession.objects.count() == 1


def test_logout_all_revokes_every_session() -> None:
    make_user("alice")
    device_a = Client(enforce_csrf_checks=True)
    device_b = Client(enforce_csrf_checks=True)
    assert headless_login(device_a, "alice").status_code == 200
    assert headless_login(device_b, "alice").status_code == 200

    response = post_json(device_a, "/api/v1/auth/logout-all", {})
    assert response.status_code == 200
    assert device_a.get("/api/v1/me").status_code == 401
    assert device_b.get("/api/v1/me").status_code == 401
    assert UserSession.objects.count() == 0


def test_password_change_event_revokes_all_sessions() -> None:
    user = make_user("alice")
    device_a = Client(enforce_csrf_checks=True)
    device_b = Client(enforce_csrf_checks=True)
    assert headless_login(device_a, "alice").status_code == 200
    assert headless_login(device_b, "alice").status_code == 200
    assert UserSession.objects.count() == 2

    account_signals.password_changed.send(sender=user.__class__, request=None, user=user)

    assert device_a.get("/api/v1/me").status_code == 401
    assert device_b.get("/api/v1/me").status_code == 401
    assert UserSession.objects.count() == 0


def test_admin_login_is_disabled_and_mfa_enrolls_via_allauth_headless() -> None:
    make_user("owner", superuser=True)
    owner_client = Client(enforce_csrf_checks=True)
    assert headless_login(owner_client, "owner").status_code == 200

    # Senza MFA l'accesso a Django Admin è negato e il login nativo non è usabile.
    admin = owner_client.get("/admin/")
    assert admin.status_code == 302
    assert admin["Location"].startswith("/admin/login/")

    login_page = owner_client.get("/admin/login/?next=/admin/")
    assert login_page.status_code == 302
    assert login_page["Location"].startswith("http://localhost:8000/login")

    native_client = Client(enforce_csrf_checks=True)
    native_post = native_client.post(
        "/admin/login/",
        {"username": "owner", "password": PASSWORD},
        HTTP_X_CSRFTOKEN=csrf_token(native_client),
    )
    assert native_post.status_code == 405
    assert "_auth_user_id" not in native_client.session

    # Attivazione TOTP dal flusso già autenticato (allauth headless).
    secret = enroll_totp(owner_client)
    assert Authenticator.objects.filter(type=Authenticator.Type.TOTP).count() == 1
    assert owner_client.get("/admin/").status_code == 200

    # Dopo il logout, un nuovo login richiede la verifica 2FA.
    cache.clear()
    assert post_json(owner_client, "/api/v1/auth/logout", {}).status_code == 200

    second = Client(enforce_csrf_checks=True)
    pending = headless_login(second, "owner")
    assert pending.status_code == 401
    flows = pending.json()["data"]["flows"]
    assert any(f["id"] == "mfa_authenticate" and f.get("is_pending") for f in flows)
    assert second.get("/api/v1/me").status_code == 401

    wrong = post_json(second, f"{HEADLESS}/auth/2fa/authenticate", {"code": "000000"})
    assert wrong.status_code != 200
    assert second.get("/api/v1/me").status_code == 401

    verified = post_json(
        second, f"{HEADLESS}/auth/2fa/authenticate", {"code": current_totp(secret)}
    )
    assert verified.status_code == 200, verified.content
    assert second.get("/api/v1/me").status_code == 200
    assert second.get("/admin/").status_code == 200


def test_staff_without_mfa_cannot_access_admin_even_if_authenticated() -> None:
    make_user("editor", staff=True)
    client = Client(enforce_csrf_checks=True)
    assert headless_login(client, "editor").status_code == 200
    assert client.get("/api/v1/me").status_code == 200

    admin = client.get("/admin/")
    assert admin.status_code == 302
    assert admin["Location"].startswith("/admin/login/")
