"""Configurazione piattaforma e audit append-only (v0.4)."""

from __future__ import annotations

from django.conf import settings
from django.db import transaction

from apps.ops.models import AppSetting, AuditLog

REGISTRATION_MODES = set(AppSetting.RegistrationMode.values)
ENV_MODE_MAP = {
    "private": AppSetting.RegistrationMode.PRIVATE,
    "invite_only": AppSetting.RegistrationMode.INVITE_ONLY,
    "public": AppSetting.RegistrationMode.PUBLIC,
}


class OpsError(Exception):
    """Errore di dominio della configurazione/audit."""


class OpsPermissionError(PermissionError):
    """Operazione riservata al Super Admin o a un permesso esplicito."""


def log_audit(
    *,
    actor=None,
    action: str,
    target_type: str = "",
    target_id: object = "",
    outcome: str = AuditLog.Outcome.SUCCESS,
    request_id: str = "",
) -> AuditLog:
    """Registra un evento audit minimale, senza segreti né contenuti personali."""
    clean_actor = None
    if actor is not None and getattr(actor, "is_authenticated", False) and actor.pk:
        clean_actor = actor
    if outcome not in AuditLog.Outcome.values:
        outcome = AuditLog.Outcome.FAILURE
    return AuditLog.objects.create(
        actor=clean_actor,
        action=(action or "")[:100],
        target_type=(str(target_type or ""))[:100],
        target_id=(str(target_id if target_id is not None else ""))[:100],
        outcome=outcome,
        request_id=(request_id or "")[:64],
    )


def env_registration_mode() -> str:
    raw = (getattr(settings, "REGISTRATION_MODE", "private") or "private").strip().lower()
    return ENV_MODE_MAP.get(raw, AppSetting.RegistrationMode.PRIVATE)


def get_app_settings() -> AppSetting:
    """Restituisce il singleton di configurazione, creandolo dai default se assente."""
    obj, _created = AppSetting.objects.get_or_create(
        pk=1,
        defaults={
            "registration_mode": env_registration_mode(),
            "provider_name": (getattr(settings, "CATALOG_PROVIDER", "manual") or "manual")[:50],
            "feature_flags": {},
        },
    )
    return obj


def registration_mode() -> str:
    return get_app_settings().registration_mode


def _require_super_admin(actor) -> None:
    if (
        actor is None
        or not getattr(actor, "is_authenticated", False)
        or not getattr(actor, "is_active", False)
        or not getattr(actor, "is_superuser", False)
    ):
        raise OpsPermissionError("Solo un Super Admin può modificare la configurazione.")


@transaction.atomic
def update_app_settings(
    actor,
    *,
    registration_mode=...,
    provider_name=...,
    feature_flags=...,
) -> AppSetting:
    _require_super_admin(actor)
    obj = AppSetting.objects.select_for_update().filter(pk=1).first()
    if obj is None:
        obj = get_app_settings()
        obj = AppSetting.objects.select_for_update().get(pk=1)
    changed: list[str] = []
    if registration_mode is not ...:
        mode = str(registration_mode or "").strip().upper()
        if mode not in REGISTRATION_MODES:
            raise OpsError("Modalità di registrazione non valida.")
        if obj.registration_mode != mode:
            obj.registration_mode = mode
            changed.append("registrationMode")
    if provider_name is not ...:
        name = str(provider_name or "").strip()
        if not name or len(name) > 50:
            raise OpsError("providerName deve essere una stringa non vuota (max 50).")
        if obj.provider_name != name:
            obj.provider_name = name
            changed.append("providerName")
    if feature_flags is not ...:
        if not isinstance(feature_flags, dict):
            raise OpsError("featureFlags deve essere un oggetto JSON.")
        for key in feature_flags:
            if not isinstance(key, str) or len(key) > 100:
                raise OpsError("Chiavi featureFlags non valide.")
        if obj.feature_flags != feature_flags:
            obj.feature_flags = feature_flags
            changed.append("featureFlags")
    if changed:
        obj.updated_by = actor
        obj.save()
        log_audit(
            actor=actor,
            action="APP_SETTINGS_UPDATED",
            target_type="app_setting",
            target_id="1",
        )
    return obj
