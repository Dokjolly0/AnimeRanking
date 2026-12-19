"""Privacy, amicizie e blocchi (plan.md §4 e §11, v0.4).

Regole chiave:
- ogni coppia di utenti ha al massimo una Friendship canonica (user_low < user_high);
- niente auto-amicizie, duplicati o richieste pendenti in direzioni opposte;
- un blocco (in qualsiasi direzione) revoca immediatamente visibilità e amicizia;
- PRIVATE = solo titolare; FRIENDS = titolare + amici accettati non bloccati;
  PUBLIC = qualsiasi utente autenticato attivo; dati non autorizzati = null, mai 0.
"""

from __future__ import annotations

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from apps.ops.services import log_audit
from apps.social.models import Friendship, PrivacySetting, UserBlock, Visibility

VISIBILITY_VALUES = set(Visibility.values)
PRIVACY_FIELDS = (
    "profile_visibility",
    "ratings_visibility",
    "lists_visibility",
    "watchlist_visibility",
    "stats_visibility",
    "reviews_visibility",
    "rankings_visibility",
)
PRIVACY_BOOL_FIELDS = ("profile_searchable", "aggregate_contribution")


class GraphError(Exception):
    """Errore di dominio di privacy/amicizie/blocchi."""


class GraphPermissionError(GraphError, PermissionError):
    """Operazione non consentita all'attore."""


class GraphNotFoundError(GraphError):
    """Utente, richiesta o amicizia non trovata (messaggio neutro)."""


class GraphValidationError(GraphError):
    """Richiesta non valida (auto-amicizia, duplicato, direzione errata, campi)."""


# --- Privacy ---------------------------------------------------------------


def get_privacy(user) -> PrivacySetting:
    obj, _created = PrivacySetting.objects.get_or_create(user=user)
    return obj


def serialize_privacy(privacy: PrivacySetting) -> dict:
    data = {field: getattr(privacy, field) for field in PRIVACY_FIELDS}
    data.update({field: bool(getattr(privacy, field)) for field in PRIVACY_BOOL_FIELDS})
    data["updated_at"] = privacy.updated_at.isoformat()
    return data


@transaction.atomic
def update_privacy(user, updates: dict) -> PrivacySetting:
    privacy = PrivacySetting.objects.select_for_update().filter(user=user).first()
    if privacy is None:
        privacy = get_privacy(user)
        privacy = PrivacySetting.objects.select_for_update().get(user=user)
    allowed = set(PRIVACY_FIELDS) | set(PRIVACY_BOOL_FIELDS)
    unknown = sorted(set(updates) - allowed)
    if unknown:
        raise GraphValidationError("Campi privacy non supportati: " + ", ".join(unknown))
    for field, value in updates.items():
        if field in PRIVACY_FIELDS:
            if value not in VISIBILITY_VALUES:
                raise GraphValidationError(f"Valore di visibilità non valido per {field}.")
            setattr(privacy, field, value)
        else:
            if not isinstance(value, bool):
                raise GraphValidationError(f"{field} deve essere booleano.")
            setattr(privacy, field, value)
    privacy.save()
    return privacy


# --- Blocchi e amicizie ----------------------------------------------------


def canonical_pair(user_a_id: int, user_b_id: int) -> tuple[int, int]:
    if user_a_id == user_b_id:
        raise GraphValidationError("Operazione non valida su se stessi.")
    return (user_a_id, user_b_id) if user_a_id < user_b_id else (user_b_id, user_a_id)


def is_blocked_between(user_a_id: int, user_b_id: int) -> bool:
    if user_a_id == user_b_id:
        return False
    return UserBlock.objects.filter(
        Q(blocker_id=user_a_id, blocked_id=user_b_id)
        | Q(blocker_id=user_b_id, blocked_id=user_a_id)
    ).exists()


def are_friends(user_a_id: int, user_b_id: int) -> bool:
    if user_a_id == user_b_id:
        return False
    low, high = canonical_pair(user_a_id, user_b_id)
    return Friendship.objects.filter(
        user_low_id=low, user_high_id=high, status=Friendship.Status.ACCEPTED
    ).exists()


def get_friendship_between(user_a_id: int, user_b_id: int) -> Friendship | None:
    if user_a_id == user_b_id:
        return None
    low, high = canonical_pair(user_a_id, user_b_id)
    return (
        Friendship.objects.select_related("user_low", "user_high", "requested_by")
        .filter(user_low_id=low, user_high_id=high)
        .first()
    )


def can_view(requester, owner, visibility: str) -> bool:
    """Autorizzazione di lettura per una sezione condivisibile dell'owner."""
    if visibility not in VISIBILITY_VALUES:
        return False
    if owner is None:
        return False
    if requester is not None and getattr(requester, "is_authenticated", False):
        if requester.pk == owner.pk:
            return bool(owner.is_active)
    elif requester is not None and getattr(requester, "pk", None) == owner.pk:
        return bool(owner.is_active)
    if not getattr(owner, "is_active", False):
        return False
    if requester is None or not getattr(requester, "is_authenticated", False):
        return False
    if not getattr(requester, "is_active", False):
        return False
    if is_blocked_between(requester.pk, owner.pk):
        return False
    if visibility == Visibility.PRIVATE:
        return False
    if visibility == Visibility.PUBLIC:
        return True
    return are_friends(requester.pk, owner.pk)


def _active_user_by_username(username: str):
    User = get_user_model()
    clean = (username or "").strip()
    if not clean:
        return None
    return User.objects.filter(username__iexact=clean, is_active=True).first()


def serialize_user_card(user) -> dict:
    return {
        "username": user.username,
        "display_name": user.public_name,
        "avatar_url": user.avatar_url or None,
    }


def search_profiles(requester, query: str, *, limit: int = 20) -> list:
    clean = (query or "").strip()
    if len(clean) < 2:
        return []
    User = get_user_model()
    blocked_ids = set(
        UserBlock.objects.filter(Q(blocker=requester) | Q(blocked=requester)).values_list(
            "blocker_id", "blocked_id"
        )
    )
    excluded = {requester.pk}
    for blocker_id, blocked_id in blocked_ids:
        excluded.add(blocker_id)
        excluded.add(blocked_id)
    queryset = (
        User.objects.filter(
            is_active=True,
            privacy__profile_searchable=True,
        )
        .filter(Q(username__icontains=clean) | Q(display_name__icontains=clean))
        .exclude(pk__in=excluded)
        .order_by("username", "pk")[: max(1, min(int(limit or 20), 50))]
    )
    return list(queryset)


def list_friends(user) -> list[dict]:
    rows = (
        Friendship.objects.filter(
            Q(user_low=user) | Q(user_high=user),
            status=Friendship.Status.ACCEPTED,
        )
        .select_related("user_low", "user_high")
        .order_by("user_low__username", "user_high__username", "pk")
    )
    results: list[dict] = []
    for friendship in rows:
        other = (
            friendship.user_high
            if friendship.user_low_id == user.pk
            else friendship.user_low
        )
        results.append(
            {
                "friendship_id": friendship.pk,
                "user": serialize_user_card(other),
                "since": (friendship.accepted_at or friendship.updated_at).isoformat(),
            }
        )
    return results


def list_friend_requests(user) -> dict:
    pending = (
        Friendship.objects.filter(
            Q(user_low=user) | Q(user_high=user), status=Friendship.Status.PENDING
        )
        .select_related("user_low", "user_high", "requested_by")
        .order_by("-created_at", "-id")
    )
    incoming: list[dict] = []
    outgoing: list[dict] = []
    for friendship in pending:
        other = (
            friendship.user_high
            if friendship.user_low_id == user.pk
            else friendship.user_low
        )
        item = {
            "id": friendship.pk,
            "user": serialize_user_card(other),
            "created_at": friendship.created_at.isoformat(),
        }
        if friendship.requested_by_id == user.pk:
            outgoing.append(item)
        else:
            incoming.append(item)
    return {"incoming": incoming, "outgoing": outgoing}


@transaction.atomic
def send_friend_request(actor, username: str) -> Friendship:
    target = _active_user_by_username(username)
    if target is None:
        raise GraphNotFoundError("Utente non trovato.")
    if target.pk == actor.pk:
        raise GraphValidationError("Non puoi inviare una richiesta di amicizia a te stesso.")
    User = get_user_model()
    locked = {
        user.pk: user
        for user in User.objects.select_for_update()
        .filter(pk__in=[actor.pk, target.pk])
        .order_by("pk")
    }
    if is_blocked_between(actor.pk, target.pk):
        # Messaggio neutro: un blocco non rivela l'esistenza/relazione dell'account.
        raise GraphNotFoundError("Utente non trovato.")
    low, high = canonical_pair(actor.pk, target.pk)
    existing = Friendship.objects.select_for_update().filter(
        user_low_id=low, user_high_id=high
    ).first()
    if existing is not None:
        if existing.status == Friendship.Status.ACCEPTED:
            raise GraphValidationError("Siete già amici.")
        raise GraphValidationError("Esiste già una richiesta di amicizia in sospeso.")
    try:
        friendship = Friendship.objects.create(
            user_low_id=low,
            user_high_id=high,
            requested_by=actor,
            status=Friendship.Status.PENDING,
        )
    except IntegrityError as exc:
        raise GraphValidationError("Esiste già una richiesta di amicizia in sospeso.") from exc
    log_audit(
        actor=locked.get(actor.pk, actor),
        action="FRIEND_REQUEST_SENT",
        target_type="friendship",
        target_id=friendship.pk,
    )
    return friendship


@transaction.atomic
def accept_friend_request(actor, friendship_id: int) -> Friendship:
    friendship = (
        Friendship.objects.select_for_update()
        .select_related("user_low", "user_high", "requested_by")
        .filter(pk=friendship_id)
        .first()
    )
    if (
        friendship is None
        or friendship.status != Friendship.Status.PENDING
        or actor.pk not in (friendship.user_low_id, friendship.user_high_id)
        or friendship.requested_by_id == actor.pk
    ):
        raise GraphNotFoundError("Richiesta di amicizia non trovata.")
    if is_blocked_between(friendship.user_low_id, friendship.user_high_id):
        raise GraphNotFoundError("Richiesta di amicizia non trovata.")
    friendship.status = Friendship.Status.ACCEPTED
    friendship.accepted_at = timezone.now()
    friendship.save(update_fields=["status", "accepted_at", "updated_at"])
    log_audit(
        actor=actor,
        action="FRIEND_REQUEST_ACCEPTED",
        target_type="friendship",
        target_id=friendship.pk,
    )
    return friendship


@transaction.atomic
def reject_friend_request(actor, friendship_id: int) -> None:
    friendship = (
        Friendship.objects.select_for_update()
        .filter(pk=friendship_id)
        .first()
    )
    if (
        friendship is None
        or friendship.status != Friendship.Status.PENDING
        or actor.pk not in (friendship.user_low_id, friendship.user_high_id)
        or friendship.requested_by_id == actor.pk
    ):
        raise GraphNotFoundError("Richiesta di amicizia non trovata.")
    friendship_id = friendship.pk
    friendship.delete()
    log_audit(
        actor=actor,
        action="FRIEND_REQUEST_REJECTED",
        target_type="friendship",
        target_id=friendship_id,
    )


@transaction.atomic
def remove_friendship(actor, friendship_id: int) -> None:
    friendship = (
        Friendship.objects.select_for_update()
        .filter(pk=friendship_id)
        .first()
    )
    if (
        friendship is None
        or actor.pk not in (friendship.user_low_id, friendship.user_high_id)
    ):
        raise GraphNotFoundError("Amicizia o richiesta non trovata.")
    was_accepted = friendship.status == Friendship.Status.ACCEPTED
    friendship_id = friendship.pk
    friendship.delete()
    log_audit(
        actor=actor,
        action="FRIEND_REMOVED" if was_accepted else "FRIEND_REQUEST_CANCELLED",
        target_type="friendship",
        target_id=friendship_id,
    )


def list_blocks(user) -> list[UserBlock]:
    return list(
        UserBlock.objects.filter(blocker=user)
        .select_related("blocked")
        .order_by("blocked__username", "pk")
    )


@transaction.atomic
def block_user(actor, username: str) -> UserBlock:
    target = _active_user_by_username(username)
    if target is None:
        raise GraphNotFoundError("Utente non trovato.")
    if target.pk == actor.pk:
        raise GraphValidationError("Non puoi bloccare te stesso.")
    User = get_user_model()
    list(
        User.objects.select_for_update()
        .filter(pk__in=[actor.pk, target.pk])
        .order_by("pk")
    )
    block, created = UserBlock.objects.get_or_create(blocker=actor, blocked=target)
    if created:
        log_audit(
            actor=actor,
            action="USER_BLOCKED",
            target_type="user",
            target_id=target.pk,
        )
    low, high = canonical_pair(actor.pk, target.pk)
    Friendship.objects.filter(user_low_id=low, user_high_id=high).delete()
    return block


@transaction.atomic
def unblock_user(actor, username: str) -> None:
    target = _active_user_by_username(username)
    if target is None:
        raise GraphNotFoundError("Utente non trovato.")
    block = UserBlock.objects.select_for_update().filter(blocker=actor, blocked=target).first()
    if block is None:
        raise GraphNotFoundError("Blocco non trovato.")
    block.delete()
    log_audit(
        actor=actor,
        action="USER_UNBLOCKED",
        target_type="user",
        target_id=target.pk,
    )
