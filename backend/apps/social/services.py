"""Inviti monouso e registrazione INVITE_ONLY (plan.md §3.3, v0.4)."""

from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta
from email.utils import parseaddr

from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.ops.models import AppSetting
from apps.ops.services import log_audit, registration_mode
from apps.social.models import Invite

INVITE_TOKEN_BYTES = 32
DEFAULT_EXPIRES_DAYS = 7
MAX_EXPIRES_DAYS = 90


class SocialError(Exception):
    """Errore di dominio sociale."""


class SocialPermissionError(SocialError, PermissionError):
    """Permesso sociale mancante."""


class InviteNotFoundError(SocialError):
    """Invito non trovato."""


class InviteValidationError(SocialError):
    """Dati invito/registrazione non validi."""


class InviteRegistrationClosedError(SocialError):
    """Registrazione tramite invito non attiva."""


class InviteInvalidError(SocialError):
    """Token invito non valido, scaduto, revocato o già usato (messaggio neutro)."""


def hash_invite_token(raw_token: str) -> str:
    return hashlib.sha256((raw_token or "").encode("utf-8")).hexdigest()


def can_manage_invites(actor) -> bool:
    return bool(
        actor is not None
        and getattr(actor, "is_authenticated", False)
        and getattr(actor, "is_active", False)
        and actor.has_perm("social.add_invite")
    )


def _require_invite_manager(actor) -> None:
    if not can_manage_invites(actor):
        raise SocialPermissionError("Permesso social.add_invite richiesto.")


def serialize_invite(invite: Invite) -> dict:
    return {
        "id": invite.pk,
        "status": invite.status,
        "email_binding": invite.email_binding,
        "expires_at": invite.expires_at.isoformat(),
        "created_at": invite.created_at.isoformat(),
        "redeemed_at": invite.redeemed_at.isoformat() if invite.redeemed_at else None,
        "revoked_at": invite.revoked_at.isoformat() if invite.revoked_at else None,
        "created_by": invite.created_by.username if invite.created_by else None,
        "redeemed_by": invite.redeemed_by.username if invite.redeemed_by else None,
    }


@transaction.atomic
def create_invite(
    actor,
    *,
    email: str = "",
    expires_in_days: int = DEFAULT_EXPIRES_DAYS,
) -> tuple[Invite, str]:
    _require_invite_manager(actor)
    clean_email = (email or "").strip().lower()
    if clean_email:
        try:
            validate_email(clean_email)
        except ValidationError as exc:
            raise InviteValidationError("Email di binding non valida.") from exc
        parsed = parseaddr(clean_email)[1]
        if parsed != clean_email:
            raise InviteValidationError("Email di binding non valida.")
    if isinstance(expires_in_days, bool) or not isinstance(expires_in_days, int):
        raise InviteValidationError("expiresInDays deve essere un intero.")
    if expires_in_days < 1 or expires_in_days > MAX_EXPIRES_DAYS:
        raise InviteValidationError(
            f"expiresInDays deve essere compreso tra 1 e {MAX_EXPIRES_DAYS}."
        )
    raw_token = secrets.token_urlsafe(INVITE_TOKEN_BYTES)
    invite = Invite.objects.create(
        created_by=actor,
        token_hash=hash_invite_token(raw_token),
        email_binding=clean_email,
        expires_at=timezone.now() + timedelta(days=expires_in_days),
    )
    log_audit(
        actor=actor,
        action="INVITE_CREATED",
        target_type="invite",
        target_id=invite.pk,
    )
    return invite, raw_token


def list_invites(actor) -> list[Invite]:
    _require_invite_manager(actor)
    return list(
        Invite.objects.select_related("created_by", "redeemed_by").order_by("-created_at", "-id")
    )


@transaction.atomic
def revoke_invite(actor, invite_id: int) -> Invite:
    _require_invite_manager(actor)
    # Lock solo la riga Invite: select_related su FK nullable produrrebbe un
    # outer join non compatibile con FOR UPDATE su PostgreSQL.
    invite = Invite.objects.select_for_update().filter(pk=invite_id).first()
    if invite is None:
        raise InviteNotFoundError("Invito non trovato.")
    if invite.redeemed_at is not None:
        raise InviteValidationError("Un invito già riscattato non può essere revocato.")
    if invite.revoked_at is None:
        invite.revoked_at = timezone.now()
        invite.save(update_fields=["revoked_at"])
        log_audit(
            actor=actor,
            action="INVITE_REVOKED",
            target_type="invite",
            target_id=invite.pk,
        )
    return Invite.objects.select_related("created_by", "redeemed_by").get(pk=invite.pk)


@transaction.atomic
def redeem_invite(
    *,
    token: str,
    username: str,
    email: str,
    password: str,
    display_name: str = "",
):
    if registration_mode() != AppSetting.RegistrationMode.INVITE_ONLY:
        raise InviteRegistrationClosedError("Registrazione tramite invito non attiva.")
    raw_token = (token or "").strip()
    if not raw_token:
        raise InviteInvalidError("Invito non valido o scaduto.")
    now = timezone.now()
    invite = (
        Invite.objects.select_for_update()
        .filter(token_hash=hash_invite_token(raw_token))
        .first()
    )
    if (
        invite is None
        or invite.revoked_at is not None
        or invite.redeemed_at is not None
        or invite.expires_at <= now
    ):
        raise InviteInvalidError("Invito non valido o scaduto.")

    clean_email = (email or "").strip().lower()
    if invite.email_binding and clean_email != invite.email_binding.lower():
        raise InviteInvalidError("Invito non valido o scaduto.")
    clean_username = (username or "").strip()
    clean_display_name = (display_name or "").strip()
    if len(clean_display_name) > 150:
        raise InviteValidationError("Nome visualizzato troppo lungo (massimo 150).")
    User = get_user_model()
    candidate = User(
        username=clean_username,
        email=clean_email,
        display_name=clean_display_name,
        status=User.Status.ACTIVE,
        is_active=True,
    )
    try:
        candidate.full_clean(exclude=["password"])
    except ValidationError as exc:
        raise InviteValidationError(
            "Username o email non validi o già utilizzati."
        ) from exc
    try:
        validate_password(password, user=candidate)
    except ValidationError as exc:
        raise InviteValidationError(" ".join(exc.messages)) from exc
    try:
        user = User.objects.create_user(
            username=candidate.username,
            email=candidate.email,
            password=password,
            display_name=clean_display_name,
            status=User.Status.ACTIVE,
        )
        EmailAddress.objects.update_or_create(
            user=user,
            email=user.email,
            defaults={"primary": True, "verified": True},
        )
        invite.redeemed_by = user
        invite.redeemed_at = now
        invite.save(update_fields=["redeemed_by", "redeemed_at"])
    except IntegrityError as exc:
        raise InviteValidationError("Username o email non validi o già utilizzati.") from exc
    log_audit(
        actor=user,
        action="INVITE_REDEEMED",
        target_type="invite",
        target_id=invite.pk,
    )
    return user
