"""Test v0.4: inviti monouso, registrazione INVITE_ONLY, permessi, audit e rate limit."""

from __future__ import annotations

import hashlib
import json
from datetime import timedelta

import pytest
from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import Client, override_settings
from django.utils import timezone

from apps.accounts.models import RateLimitCounter
from apps.ops.models import AppSetting, AuditLog
from apps.ops.services import update_app_settings
from apps.social.models import Invite

pytestmark = pytest.mark.django_db

PASSWORD = "Str0ng-Passw0rd!2026"
NEW_PASSWORD = "Nuova-Password!2026"
HEADLESS = "/api/v1/auth/browser/v1"


def make_user(username: str, *, superuser: bool = False):
    User = get_user_model()
    email = f"{username}@example.com"
    if superuser:
        return User.objects.create_superuser(username=username, email=email, password=PASSWORD)
    return User.objects.create_user(username=username, email=email, password=PASSWORD)


def csrf_token(client: Client) -> str:
    return client.get("/api/v1/auth/csrf").json()["csrfToken"]


def logged_client(username: str, password: str = PASSWORD) -> Client:
    client = Client(enforce_csrf_checks=True)
    response = client.post(
        f"{HEADLESS}/auth/login",
        data=json.dumps({"username": username, "password": password}),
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
def owner_client(owner):
    return logged_client("owner")


@pytest.fixture
def invite_mode(owner):
    update_app_settings(owner, registration_mode="INVITE_ONLY")
    return owner


def _create_invite(client: Client, **extra) -> dict:
    response = call(client, "post", "/api/v1/invites", {"expiresInDays": 7, **extra})
    assert response.status_code == 201, response.content
    return response.json()


def _redeem_payload(token: str, **overrides) -> dict:
    return {
        "token": token,
        "username": "nuovo_utente",
        "email": "nuovo@example.com",
        "password": NEW_PASSWORD,
        "displayName": "Nuovo Utente",
        **overrides,
    }


def test_invite_permissions_creation_hashing_listing_revoke_and_audit(owner, owner_client) -> None:
    # Anonimo: 401. Utente ordinario: 403.
    anon = Client()
    assert anon.get("/api/v1/invites").status_code == 401
    assert Client(enforce_csrf_checks=True).post("/api/v1/invites").status_code in (401, 403)
    make_user("alice")
    alice = logged_client("alice")
    assert alice.get("/api/v1/invites").status_code == 403
    assert call(alice, "post", "/api/v1/invites", {}).status_code == 403
    assert call(alice, "post", "/api/v1/invites/1/revoke", {}).status_code == 403

    # Admin nativo (gruppo Admin + is_staff + permesso social.add_invite) può invitare.
    admin_user = make_user("staff_admin")
    admin_user.is_staff = True
    admin_user.save(update_fields=["is_staff"])
    admin_user.groups.add(Group.objects.get(name="Admin"))
    admin = logged_client("staff_admin")
    assert admin_user.has_perm("social.add_invite")
    admin_invite = _create_invite(admin, email="Amico@Example.com", expiresInDays=3)
    assert admin_invite["emailBinding"] == "amico@example.com"
    assert admin_invite["token"] and len(admin_invite["token"]) >= 32

    # Super Admin: crea, token salvato solo come hash, risposta di lista senza token/hash.
    created = _create_invite(owner_client, expiresInDays=10)
    invite = Invite.objects.get(pk=created["id"])
    raw_token = created["token"]
    assert invite.token_hash == hashlib.sha256(raw_token.encode()).hexdigest()
    assert raw_token not in invite.token_hash
    assert invite.created_by_id == owner.pk
    assert invite.status == "ACTIVE"
    assert not hasattr(invite, "token")
    audit = AuditLog.objects.filter(action="INVITE_CREATED", target_id=str(invite.pk)).get()
    assert audit.actor_id == owner.pk
    assert raw_token not in str(audit.__dict__)

    listing = owner_client.get("/api/v1/invites")
    assert listing.status_code == 200
    rows = listing.json()
    assert len(rows) == 2
    text = listing.content.decode("utf-8")
    assert raw_token not in text
    assert "tokenHash" not in text and "token_hash" not in text
    row = next(item for item in rows if item["id"] == invite.pk)
    assert row["status"] == "ACTIVE"
    assert row["expiresAt"] and row["createdAt"]
    assert row["createdBy"] == "owner"
    assert row["redeemedBy"] is None and row["redeemedAt"] is None and row["revokedAt"] is None

    # Validazione input creazione.
    for bad in (
        {"email": "non-una-email"},
        {"expiresInDays": 0},
        {"expiresInDays": 91},
        {"expiresInDays": "sette"},
        {"extra": 1},
    ):
        response = call(owner_client, "post", "/api/v1/invites", bad)
        assert response.status_code in (400, 422), (bad, response.content)

    # Revoca: idempotente, audit una sola volta, invito riscattato non revocabile.
    assert call(alice, "post", f"/api/v1/invites/{invite.pk}/revoke", {}).status_code == 403
    assert call(owner_client, "post", "/api/v1/invites/999999/revoke", {}).status_code == 404
    revoked = call(owner_client, "post", f"/api/v1/invites/{invite.pk}/revoke", {})
    assert revoked.status_code == 200, revoked.content
    assert revoked.json()["status"] == "REVOKED"
    assert revoked.json()["revokedAt"]
    assert call(owner_client, "post", f"/api/v1/invites/{invite.pk}/revoke", {}).status_code == 200
    assert AuditLog.objects.filter(action="INVITE_REVOKED", target_id=str(invite.pk)).count() == 1

    # Senza CSRF nessuna creazione.
    no_csrf = Client(enforce_csrf_checks=True)
    no_csrf.force_login(owner)
    rejected = no_csrf.post(
        "/api/v1/invites",
        data=json.dumps({}),
        content_type="application/json",
    )
    assert rejected.status_code == 403
    assert Invite.objects.count() == 2


def test_redeem_requires_invite_mode_and_works_end_to_end(owner, owner_client) -> None:
    created = _create_invite(owner_client, email="", expiresInDays=5)
    token = created["token"]
    anon = Client(enforce_csrf_checks=True)

    # Modalità PRIVATE (default): registrazione tramite invito chiusa.
    assert AppSetting.objects.get(pk=1).registration_mode == "PRIVATE"
    closed = call(anon, "post", "/api/v1/invites/redeem", _redeem_payload(token))
    assert closed.status_code == 403
    assert closed.json()["error"]["code"] == "FORBIDDEN"
    assert not get_user_model().objects.filter(username="nuovo_utente").exists()

    # Anche PUBLIC non abilita il riscatto inviti.
    update_app_settings(owner, registration_mode="PUBLIC")
    assert call(anon, "post", "/api/v1/invites/redeem", _redeem_payload(token)).status_code == 403

    update_app_settings(owner, registration_mode="INVITE_ONLY")
    # Senza CSRF rifiutato.
    no_csrf = Client(enforce_csrf_checks=True)
    rejected = no_csrf.post(
        "/api/v1/invites/redeem",
        data=json.dumps(_redeem_payload(token)),
        content_type="application/json",
    )
    assert rejected.status_code == 403

    redeemed = call(anon, "post", "/api/v1/invites/redeem", _redeem_payload(token))
    assert redeemed.status_code == 201, redeemed.content
    body = redeemed.json()
    assert body["username"] == "nuovo_utente"
    assert body["detail"].startswith("Account creato")
    new_user = get_user_model().objects.get(username="nuovo_utente")
    assert body["userId"] == new_user.pk
    assert new_user.email == "nuovo@example.com"
    assert new_user.display_name == "Nuovo Utente"
    assert new_user.status == "ACTIVE" and new_user.is_active
    assert not new_user.is_staff and not new_user.is_superuser
    assert EmailAddress.objects.get(user=new_user).verified is True
    assert new_user.check_password(NEW_PASSWORD)

    invite = Invite.objects.get(pk=created["id"])
    assert invite.redeemed_by_id == new_user.pk and invite.redeemed_at is not None
    assert invite.status == "REDEEMED"
    audit = AuditLog.objects.get(action="INVITE_REDEEMED", target_id=str(invite.pk))
    assert audit.actor_id == new_user.pk

    # Il nuovo utente accede regolarmente.
    new_client = logged_client("nuovo_utente", NEW_PASSWORD)
    me = new_client.get("/api/v1/me").json()
    assert me["username"] == "nuovo_utente"
    assert me["canInvite"] is False

    # Monouso: secondo riscatto rifiutato con messaggio neutro.
    again = call(
        Client(enforce_csrf_checks=True),
        "post",
        "/api/v1/invites/redeem",
        _redeem_payload(token),
    )
    assert again.status_code == 400
    assert again.json()["error"]["message"] == "Invito non valido o scaduto."
    assert Invite.objects.filter(redeemed_at__isnull=False).count() == 1
    # Invito già riscattato non revocabile.
    revoke = call(owner_client, "post", f"/api/v1/invites/{created['id']}/revoke", {})
    assert revoke.status_code == 400


def test_redeem_validation_invalid_expired_revoked_binding_and_failures(
    owner, owner_client, invite_mode
) -> None:
    anon = Client(enforce_csrf_checks=True)
    token = _create_invite(owner_client)["token"]

    # Token errato / mancante.
    for bad_token in ("token-sbagliato", "   "):
        response = call(anon, "post", "/api/v1/invites/redeem", _redeem_payload(bad_token))
        assert response.status_code == 400
        assert response.json()["error"]["message"] == "Invito non valido o scaduto."

    # Email binding: mismatch rifiutato, match case-insensitive accettato.
    bound = _create_invite(owner_client, email="Destinatario@Example.com")["token"]
    mismatch = call(
        anon,
        "post",
        "/api/v1/invites/redeem",
        _redeem_payload(bound, username="altro", email="altro@example.com"),
    )
    assert mismatch.status_code == 400
    assert mismatch.json()["error"]["message"] == "Invito non valido o scaduto."

    # username/email duplicati e password debole: errore 400 e invito ancora utilizzabile.
    duplicate = call(
        anon,
        "post",
        "/api/v1/invites/redeem",
        _redeem_payload(bound, username="owner", email="destinatario@example.com"),
    )
    assert duplicate.status_code == 400
    weak = call(
        anon,
        "post",
        "/api/v1/invites/redeem",
        _redeem_payload(bound, password="123", email="destinatario@example.com"),
    )
    assert weak.status_code == 400
    assert Invite.objects.get(email_binding="destinatario@example.com").status == "ACTIVE"
    ok = call(
        anon,
        "post",
        "/api/v1/invites/redeem",
        _redeem_payload(
            bound,
            username="destinatario",
            email="DESTINATARIO@example.com",
            password=NEW_PASSWORD,
            displayName="",
        ),
    )
    assert ok.status_code == 201, ok.content
    assert get_user_model().objects.filter(username="destinatario").exists()

    # Scaduto.
    expired_invite = Invite.objects.get(token_hash=hashlib.sha256(token.encode()).hexdigest())
    Invite.objects.filter(pk=expired_invite.pk).update(
        expires_at=timezone.now() - timedelta(minutes=1)
    )
    expired = call(anon, "post", "/api/v1/invites/redeem", _redeem_payload(token))
    assert expired.status_code == 400
    assert expired.json()["error"]["message"] == "Invito non valido o scaduto."

    # Revocato.
    revoked_token = _create_invite(owner_client)["token"]
    revoked_invite = Invite.objects.get(
        token_hash=hashlib.sha256(revoked_token.encode()).hexdigest()
    )
    call(owner_client, "post", f"/api/v1/invites/{revoked_invite.pk}/revoke", {})
    revoked = call(anon, "post", "/api/v1/invites/redeem", _redeem_payload(revoked_token))
    assert revoked.status_code == 400
    assert revoked.json()["error"]["message"] == "Invito non valido o scaduto."

    # Campi extra rifiutati dallo schema.
    extra = call(
        anon, "post", "/api/v1/invites/redeem", {**_redeem_payload(token), "is_superuser": True}
    )
    assert extra.status_code in (400, 422)
    assert not get_user_model().objects.filter(is_superuser=True, username="nuovo_utente").exists()


@override_settings(
    RATE_LIMIT_RATES={"user": "100000/min", "export": "100000/hour", "invite": "1/hour"}
)
def test_redeem_is_rate_limited(owner, owner_client, invite_mode) -> None:
    RateLimitCounter.objects.all().delete()
    anon = Client(enforce_csrf_checks=True)
    first = call(anon, "post", "/api/v1/invites/redeem", _redeem_payload("inesistente"))
    assert first.status_code == 400
    second = call(anon, "post", "/api/v1/invites/redeem", _redeem_payload("inesistente"))
    assert second.status_code == 429, second.content
    assert int(second["Retry-After"]) >= 1
    assert second.json()["error"]["code"] == "RATE_LIMITED"
