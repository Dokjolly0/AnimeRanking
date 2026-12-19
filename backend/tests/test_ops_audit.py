"""Test v0.4: AuditLog append-only, AppSetting singleton e hook di audit."""

from __future__ import annotations

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client

from apps.accounts.services import (
    set_user_access,
    suspend_user,
)
from apps.catalog.services import create_manual_anime
from apps.ops.models import AppSetting, AuditLog, OpsStatusEvent
from apps.ops.services import (
    OpsError,
    OpsPermissionError,
    get_app_settings,
    log_audit,
    registration_mode,
    update_app_settings,
)

pytestmark = pytest.mark.django_db

PASSWORD = "Str0ng-Passw0rd!2026"


def make_user(username: str, *, superuser: bool = False, staff: bool = False):
    User = get_user_model()
    email = f"{username}@example.com"
    if superuser:
        return User.objects.create_superuser(username=username, email=email, password=PASSWORD)
    if staff:
        return User.objects.create_user(
            username=username, email=email, password=PASSWORD, is_staff=True
        )
    return User.objects.create_user(username=username, email=email, password=PASSWORD)


def test_audit_log_is_append_only_and_sanitizes_actor() -> None:
    entry = log_audit(
        actor=None,
        action="TEST_ACTION",
        target_type="thing",
        target_id=123,
        request_id="req-1",
    )
    assert entry.actor is None
    assert entry.target_id == "123"
    entry.action = "TAMPERED"
    with pytest.raises(TypeError):
        entry.save()
    with pytest.raises(TypeError):
        entry.delete()
    with pytest.raises(TypeError):
        AuditLog.objects.filter(pk=entry.pk).update(action="TAMPERED")
    with pytest.raises(TypeError):
        AuditLog.objects.filter(pk=entry.pk).delete()
    # Anche il valore di outcome non valido viene degradato in modo sicuro.
    bad = log_audit(action="X", outcome="boh")
    assert bad.outcome == AuditLog.Outcome.FAILURE


def test_app_settings_singleton_default_update_permissions_and_audit() -> None:
    settings_obj = get_app_settings()
    assert settings_obj.pk == 1
    assert settings_obj.registration_mode == AppSetting.RegistrationMode.PRIVATE
    assert registration_mode() == "PRIVATE"

    admin = make_user("admin", staff=True)
    with pytest.raises(OpsPermissionError):
        update_app_settings(admin, registration_mode="INVITE_ONLY")
    with pytest.raises(OpsPermissionError):
        update_app_settings(None, registration_mode="INVITE_ONLY")

    superuser = make_user("owner", superuser=True)
    # Nessuna modifica → nessun audit.
    update_app_settings(superuser, registration_mode="PRIVATE")
    assert AuditLog.objects.filter(action="APP_SETTINGS_UPDATED").count() == 0

    updated = update_app_settings(
        superuser,
        registration_mode="invite_only",
        provider_name=" manual ",
        feature_flags={"community_enabled": False},
    )
    assert updated.registration_mode == "INVITE_ONLY"
    assert updated.provider_name == "manual"
    assert updated.feature_flags == {"community_enabled": False}
    assert updated.updated_by_id == superuser.pk
    audit = AuditLog.objects.get(action="APP_SETTINGS_UPDATED")
    assert audit.actor_id == superuser.pk
    assert audit.target_id == "1"
    assert "INVITE_ONLY" not in str(audit.__dict__)

    for kwargs in (
        {"registration_mode": "PUBBLICA"},
        {"registration_mode": ""},
        {"provider_name": "  "},
        {"provider_name": "x" * 51},
        {"feature_flags": ["non", "dict"]},
        {"feature_flags": {"x" * 101: True}},
    ):
        with pytest.raises(OpsError):
            update_app_settings(superuser, **kwargs)
    assert AppSetting.objects.count() == 1
    assert AuditLog.objects.filter(action="APP_SETTINGS_UPDATED").count() == 1


def test_account_and_catalog_services_write_audit_without_secrets() -> None:
    owner = make_user("owner", superuser=True)
    target = make_user("target")
    created = create_manual_anime(
        actor=owner, title_display="Audit Anime", genre_slugs=["romance"]
    )
    catalog_log = AuditLog.objects.get(action="MANUAL_ANIME_CREATED")
    assert catalog_log.actor_id == owner.pk
    assert catalog_log.target_id == str(created.pk)
    assert "Audit Anime" not in str(catalog_log.__dict__)

    suspend_user(target.pk, actor=owner)
    assert AuditLog.objects.filter(action="USER_SUSPENDED", target_id=str(target.pk)).exists()

    # set_user_access senza cambiamenti non scrive audit.
    set_user_access(target.pk, actor=owner)
    assert AuditLog.objects.filter(action="USER_ACCESS_UPDATED").count() == 0
    set_user_access(target.pk, actor=owner, is_staff=True)
    access_log = AuditLog.objects.get(action="USER_ACCESS_UPDATED")
    assert access_log.target_id == str(target.pk)
    assert "is_staff" not in access_log.action.lower()


def test_ops_status_command_and_admin_dashboard() -> None:
    import io

    from allauth.mfa.models import Authenticator

    out = io.StringIO()
    call_command(
        "record_ops_status",
        "--kind",
        "backup",
        "--outcome",
        "success",
        "--note",
        "dump notturno cifrato",
        "--occurred-at",
        "2026-12-19T03:15:00Z",
        stdout=out,
    )
    assert "Backup - Successo" in out.getvalue()
    call_command(
        "record_ops_status",
        "--kind",
        "restore-check",
        "--outcome",
        "failure",
        "--note",
        "target non raggiungibile",
    )
    assert OpsStatusEvent.objects.count() == 2
    from django.core.management.base import CommandError

    with pytest.raises(CommandError):
        call_command(
            "record_ops_status",
            "--kind",
            "backup",
            "--outcome",
            "success",
            "--occurred-at",
            "non-una-data",
        )
    with pytest.raises(CommandError):
        call_command(
            "record_ops_status",
            "--kind",
            "backup",
            "--outcome",
            "success",
            "--note",
            "x" * 256,
        )

    owner = make_user("dashboard_owner", superuser=True)
    make_user("sospeso")
    suspended = get_user_model().objects.get(username="sospeso")
    suspended.status = "SUSPENDED"
    suspended.is_active = False
    suspended.save(update_fields=["status", "is_active"])
    create_manual_anime(
        actor=owner, title_display="Dashboard Anime", genre_slugs=["romance"]
    )
    Authenticator.objects.create(
        user=owner, type=Authenticator.Type.TOTP, data={"secret": "encrypted-placeholder"}
    )
    client = Client()
    client.force_login(owner)
    response = client.get("/admin/")
    assert response.status_code == 200, response.content
    html = response.content.decode("utf-8")
    assert "Stato della piattaforma" in html
    assert "Account attivi" in html
    assert "Account sospesi" in html
    assert "Titoli nel catalogo locale" in html
    assert "operativo" in html
    assert "dump notturno cifrato" in html
    assert "target non raggiungibile" in html
    assert "Gate provider esterno: aperto" in html
    assert "Community interna: non attiva" in html
    assert "Dashboard Anime" not in html  # il pannello mostra conteggi, non contenuti personali
    # Le viste admin di audit/eventi restano in sola lettura.
    audit_admin = client.get("/admin/ops/auditlog/")
    assert audit_admin.status_code == 200
    status_admin = client.get("/admin/ops/opsstatusevent/")
    assert status_admin.status_code == 200
