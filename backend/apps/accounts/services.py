from __future__ import annotations

from collections.abc import Iterable

from allauth.usersessions.models import UserSession
from django.contrib.auth.base_user import AbstractBaseUser
from django.contrib.auth.models import Group
from django.contrib.sessions.models import Session
from django.db import transaction

from apps.accounts.models import User
from apps.ops.services import log_audit


class LastSuperAdminError(Exception):
    """Impedisce di lasciare la piattaforma senza un Super Admin attivo."""


class AccountPermissionError(PermissionError):
    """Operazione ammessa solo a ruoli/permessi superiori o su utenti gestibili."""


def revoke_all_sessions(user: AbstractBaseUser) -> int:
    """Revoca lato server tutte le sessioni dell'utente, su ogni dispositivo.

    Usa UserSession di django-allauth per le sessioni tracciate e, come difesa
    aggiuntiva, elimina anche eventuali sessioni Django residue riconducibili
    all'utente. Ritorna il numero di sessioni/record rimossi (indicativo).
    """
    user_id = str(user.pk)
    removed = 0

    for user_session in list(UserSession.objects.filter(user_id=user.pk)):
        user_session.end()
        removed += 1

    for session in Session.objects.iterator():
        try:
            data = session.get_decoded()
        except Exception:  # sessione corrotta o non decodificabile
            continue
        if str(data.get("_auth_user_id", "")) == user_id:
            session.delete()
            removed += 1
    return removed


def _require_actor(actor: User | None) -> User:
    if actor is None or not getattr(actor, "is_authenticated", False) or not actor.is_active:
        raise AccountPermissionError("Attore non autenticato o non attivo.")
    return actor


def _lock_user(user_id: int) -> User:
    return User.objects.select_for_update().get(pk=user_id)


def _lock_active_superusers() -> list[User]:
    return list(
        User.objects.select_for_update()
        .filter(is_superuser=True, is_active=True)
        .order_by("pk")
    )


def _assert_can_manage(actor: User, target: User) -> None:
    """Super Admin gestisce chiunque; l'Admin nativo solo utenti ordinari."""
    actor = _require_actor(actor)
    if actor.is_superuser:
        return
    if not (actor.is_staff and actor.has_perm("accounts.change_user")):
        raise AccountPermissionError("Permesso accounts.change_user richiesto.")
    if target.is_staff or target.is_superuser:
        raise AccountPermissionError("Un Admin non può gestire account staff o Super Admin.")


def suspend_user(user_id: int, *, actor: User) -> User:
    """Sospende un account e revoca tutte le sue sessioni."""
    with transaction.atomic():
        # Blocca prima gli eventuali Super Admin attivi per serializzare le decisioni
        # sull'ultimo Super Admin, poi la riga target.
        prospective = User.objects.only("is_superuser").get(pk=user_id)
        active_supers = _lock_active_superusers() if prospective.is_superuser else []
        target = _lock_user(user_id)
        _assert_can_manage(actor, target)

        if target.is_superuser and target.is_active:
            still_active = [s for s in active_supers if s.is_active]
            if len(still_active) <= 1:
                raise LastSuperAdminError("Non puoi sospendere l'ultimo Super Admin attivo.")

        target.status = User.Status.SUSPENDED
        target.is_active = False
        target.save(update_fields=["status", "is_active", "updated_at"])
        revoke_all_sessions(target)
        log_audit(
            actor=actor,
            action="USER_SUSPENDED",
            target_type="user",
            target_id=target.pk,
        )
        return target


def reactivate_user(user_id: int, *, actor: User) -> User:
    """Riattiva un account senza ripristinare le sessioni precedenti."""
    with transaction.atomic():
        target = _lock_user(user_id)
        _assert_can_manage(actor, target)
        target.status = User.Status.ACTIVE
        target.is_active = True
        target.save(update_fields=["status", "is_active", "updated_at"])
        log_audit(
            actor=actor,
            action="USER_REACTIVATED",
            target_type="user",
            target_id=target.pk,
        )
        return target


def set_user_access(
    user_id: int,
    *,
    actor: User,
    is_staff: bool | None = None,
    is_superuser: bool | None = None,
    group_names: Iterable[str] | None = None,
) -> User:
    """Modifica flag staff/superuser e gruppi. Solo un Super Admin autenticato.

    Se i permessi cambiano, tutte le sessioni del target vengono revocate.
    """
    actor = _require_actor(actor)
    if not actor.is_superuser:
        raise AccountPermissionError("Solo un Super Admin può modificare ruoli e permessi.")

    with transaction.atomic():
        prospective = User.objects.only("is_superuser").get(pk=user_id)
        active_supers = _lock_active_superusers() if prospective.is_superuser else []
        target = _lock_user(user_id)

        new_is_staff = target.is_staff if is_staff is None else bool(is_staff)
        new_is_superuser = target.is_superuser if is_superuser is None else bool(is_superuser)

        if target.is_superuser and target.is_active and (
            not new_is_superuser or not new_is_staff
        ):
            still_active = [s for s in active_supers if s.is_active]
            if len(still_active) <= 1:
                raise LastSuperAdminError(
                    "Non puoi retrocedere l'ultimo Super Admin attivo."
                )

        groups = None
        if group_names is not None:
            names = list(dict.fromkeys(group_names))
            groups = list(Group.objects.filter(name__in=names))
            if len(groups) != len(names):
                raise ValueError("Uno o più gruppi richiesti non esistono.")

        old_group_ids = set(target.groups.values_list("pk", flat=True))
        new_group_ids = old_group_ids if groups is None else {g.pk for g in groups}
        access_changed = (
            new_is_staff != target.is_staff
            or new_is_superuser != target.is_superuser
            or new_group_ids != old_group_ids
        )

        if not access_changed:
            return target

        target.is_staff = new_is_staff
        target.is_superuser = new_is_superuser
        target.save(update_fields=["is_staff", "is_superuser", "updated_at"])
        if groups is not None:
            target.groups.set(groups)
        revoke_all_sessions(target)
        log_audit(
            actor=actor,
            action="USER_ACCESS_UPDATED",
            target_type="user",
            target_id=target.pk,
        )
        return target


def delete_user(user_id: int, *, actor: User) -> None:
    """Elimina un account; non può eliminare l'ultimo Super Admin attivo."""
    actor = _require_actor(actor)
    if not actor.is_superuser:
        raise AccountPermissionError("Solo un Super Admin può eliminare account.")
    with transaction.atomic():
        prospective = User.objects.only("is_superuser").get(pk=user_id)
        active_supers = _lock_active_superusers() if prospective.is_superuser else []
        target = _lock_user(user_id)
        if target.is_superuser and target.is_active:
            still_active = [s for s in active_supers if s.is_active]
            if len(still_active) <= 1:
                raise LastSuperAdminError("Non puoi eliminare l'ultimo Super Admin attivo.")
        revoke_all_sessions(target)
        target_id = target.pk
        target.delete()
        log_audit(
            actor=actor,
            action="USER_DELETED",
            target_type="user",
            target_id=target_id,
        )
