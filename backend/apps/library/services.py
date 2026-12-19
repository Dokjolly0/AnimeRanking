"""Dominio del tracker personale: transizioni, progresso atomico, idempotenza."""

from __future__ import annotations

import hashlib
import uuid
from datetime import date, timedelta
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone

from apps.catalog.models import Anime
from apps.library.models import IdempotencyKey, UserActivity, UserAnime, WatchCycle

UNSET = object()
IDEMPOTENCY_RETENTION = timedelta(hours=24)


class LibraryError(Exception):
    """Errore di dominio del tracker."""


class LibraryValidationError(LibraryError):
    """Input o stato non validi."""


class LibraryNotFoundError(LibraryError):
    """Anime o record personale inesistente per l'utente."""


class VersionConflictError(LibraryError):
    def __init__(self, current_version: int) -> None:
        super().__init__("Versione obsoleta.")
        self.current_version = current_version


class IdempotencyKeyReuseError(LibraryError):
    """Stessa Idempotency-Key con una richiesta diversa."""


class ProgressLimitError(LibraryError):
    """Il progresso supererebbe il totale noto di episodi."""


def score_to_tenths(score: Decimal | None) -> int | None:
    if score is None:
        return None
    tenths = score * Decimal("10")
    if tenths != tenths.to_integral_value():
        raise LibraryValidationError("Il voto può avere al massimo una cifra decimale.")
    value = int(tenths)
    if value < 10 or value > 100:
        raise LibraryValidationError("Il voto deve essere compreso tra 1,0 e 10,0.")
    return value


def tenths_to_score(tenths: int | None) -> Decimal | None:
    if tenths is None:
        return None
    return (Decimal(tenths) / Decimal("10")).quantize(Decimal("0.1"))


def serialize_tracking(entry: UserAnime) -> dict:
    score = tenths_to_score(entry.score_tenths)
    return {
        "id": entry.pk,
        "animeId": entry.anime_id,
        "status": entry.status,
        "progress": entry.progress,
        "score": float(score) if score is not None else None,
        "favorite": entry.favorite,
        "priority": entry.priority,
        "startedOn": entry.started_on.isoformat() if entry.started_on else None,
        "completedOn": entry.completed_on.isoformat() if entry.completed_on else None,
        "privateNote": entry.private_note,
        "version": entry.version,
        "createdAt": entry.created_at.isoformat(),
        "updatedAt": entry.updated_at.isoformat(),
    }


def _validate_dates(started_on: date | None, completed_on: date | None) -> None:
    if started_on and completed_on and completed_on < started_on:
        raise LibraryValidationError(
            "La data di completamento non può precedere la data di inizio."
        )


def _validate_progress(progress: int, anime: Anime) -> None:
    if progress < 0:
        raise LibraryValidationError("Il progresso non può essere negativo.")
    if anime.episode_count is not None and progress > anime.episode_count:
        raise LibraryValidationError(
            f"Il progresso ({progress}) supera il totale noto di episodi ({anime.episode_count})."
        )


def _get_anime(anime_id: int) -> Anime:
    try:
        return Anime.objects.get(pk=anime_id)
    except Anime.DoesNotExist as exc:
        raise LibraryNotFoundError("Anime non trovato.") from exc


def _check_note(private_note: str) -> str:
    note = (private_note or "").strip()
    if len(note) > 5000:
        raise LibraryValidationError("La nota privata è troppo lunga (massimo 5000 caratteri).")
    return note


@transaction.atomic
def create_library_entry(
    user,
    anime_id: int,
    *,
    status: str = UserAnime.Status.PLANNING,
    progress: int = 0,
    score: Decimal | None = None,
    favorite: bool = False,
    priority: str = UserAnime.Priority.NORMAL,
    started_on: date | None = None,
    completed_on: date | None = None,
    private_note: str = "",
) -> tuple[UserAnime, bool]:
    """Crea il record personale; se esiste già lo restituisce senza modificarlo."""
    anime = _get_anime(anime_id)
    existing = UserAnime.objects.select_for_update().filter(user=user, anime=anime).first()
    if existing is not None:
        return existing, False

    if status not in UserAnime.Status.values:
        raise LibraryValidationError("Stato di visione non valido.")
    if priority not in UserAnime.Priority.values:
        raise LibraryValidationError("Priorità non valida.")
    _validate_progress(progress, anime)
    score_tenths = score_to_tenths(score)
    note = _check_note(private_note)
    _validate_dates(started_on, completed_on)

    entry = UserAnime.objects.create(
        user=user,
        anime=anime,
        status=status,
        progress=progress,
        score_tenths=score_tenths,
        favorite=bool(favorite),
        priority=priority,
        started_on=started_on,
        completed_on=completed_on,
        private_note=note,
        version=1,
    )
    WatchCycle.objects.create(
        user_anime=entry,
        cycle_number=1,
        progress=entry.progress,
        started_on=entry.started_on,
        completed_on=entry.completed_on,
    )
    UserActivity.objects.create(
        user=user,
        anime=anime,
        event_type=UserActivity.EventType.CREATED,
        payload_minimal={"status": entry.status},
    )
    return entry, True


def sync_current_cycle(entry: UserAnime) -> WatchCycle:
    """Allinea il ciclo corrente (numero massimo) ai dati del record personale."""
    cycle = (
        WatchCycle.objects.select_for_update()
        .filter(user_anime=entry)
        .order_by("-cycle_number", "-id")
        .first()
    )
    if cycle is None:
        return WatchCycle.objects.create(
            user_anime=entry,
            cycle_number=1,
            progress=entry.progress,
            started_on=entry.started_on,
            completed_on=entry.completed_on,
        )
    cycle.progress = entry.progress
    cycle.started_on = entry.started_on
    cycle.completed_on = entry.completed_on
    cycle.save(update_fields=["progress", "started_on", "completed_on"])
    return cycle


@transaction.atomic
def update_library_entry(
    user,
    anime_id: int,
    *,
    version: int,
    status=UNSET,
    progress=UNSET,
    score=UNSET,
    favorite=UNSET,
    priority=UNSET,
    started_on=UNSET,
    completed_on=UNSET,
    private_note=UNSET,
) -> UserAnime:
    entry = (
        UserAnime.objects.select_for_update()
        .select_related("anime")
        .filter(user=user, anime_id=anime_id)
        .first()
    )
    if entry is None:
        raise LibraryNotFoundError("Record personale non trovato.")
    if entry.version != version:
        raise VersionConflictError(entry.version)

    previous_status = entry.status
    if status is not UNSET:
        if status not in UserAnime.Status.values:
            raise LibraryValidationError("Stato di visione non valido.")
        entry.status = status
    if progress is not UNSET:
        _validate_progress(progress, entry.anime)
        entry.progress = progress
    if score is not UNSET:
        entry.score_tenths = score_to_tenths(score)
    if favorite is not UNSET:
        entry.favorite = bool(favorite)
    if priority is not UNSET:
        if priority not in UserAnime.Priority.values:
            raise LibraryValidationError("Priorità non valida.")
        entry.priority = priority
    if started_on is not UNSET:
        entry.started_on = started_on
    if completed_on is not UNSET:
        entry.completed_on = completed_on
    if private_note is not UNSET:
        entry.private_note = _check_note(private_note)

    if entry.status == UserAnime.Status.COMPLETED and entry.completed_on is None:
        entry.completed_on = timezone.localdate()
    _validate_dates(entry.started_on, entry.completed_on)

    entry.version = F("version") + 1
    entry.save()
    entry.refresh_from_db(fields=["version", "updated_at"])
    sync_current_cycle(entry)
    if entry.status != previous_status:
        UserActivity.objects.create(
            user=user,
            anime=entry.anime,
            event_type=UserActivity.EventType.STATUS_CHANGED,
            payload_minimal={"from": previous_status, "to": entry.status},
        )
    return entry


@transaction.atomic
def delete_library_entry(user, anime_id: int) -> None:
    entry = UserAnime.objects.filter(user=user, anime_id=anime_id).select_related("anime").first()
    if entry is None:
        raise LibraryNotFoundError("Record personale non trovato.")
    anime = entry.anime
    entry.delete()
    UserActivity.objects.create(
        user=user,
        anime=anime,
        event_type=UserActivity.EventType.DELETED,
        payload_minimal={},
    )


def _canonical_key(raw_key: str) -> str:
    if not raw_key or not raw_key.strip():
        raise LibraryValidationError("Header Idempotency-Key obbligatorio.")
    try:
        parsed = uuid.UUID(raw_key.strip())
    except (ValueError, AttributeError) as exc:
        raise LibraryValidationError("Idempotency-Key deve essere un UUID valido.") from exc
    return str(parsed)


def _progress_request_hash(user, anime_id: int) -> str:
    return hashlib.sha256(f"{user.pk}:{anime_id}:progress:+1".encode()).hexdigest()


def _replayed_result(existing: IdempotencyKey, request_hash: str) -> dict:
    if existing.request_hash != request_hash:
        raise IdempotencyKeyReuseError("Idempotency-Key già usata con una richiesta diversa.")
    return existing.response_metadata


@transaction.atomic
def increment_progress(user, anime_id: int, *, idempotency_key: str) -> dict:
    """Incrementa il progresso di 1 in modo atomico e idempotente.

    Restituisce lo snapshot della risposta (serializzato in camelCase): al retry
    con la stessa chiave restituisce esattamente lo stesso snapshot senza
    incrementare di nuovo. Il lock sulla riga ``user_anime`` serializza le
    richieste concorrenti dello stesso titolo.
    """
    action_key = _canonical_key(idempotency_key)
    request_hash = _progress_request_hash(user, anime_id)

    try:
        with transaction.atomic():
            entry = (
                UserAnime.objects.select_for_update()
                .select_related("anime")
                .filter(user=user, anime_id=anime_id)
                .first()
            )
            if entry is None:
                raise LibraryNotFoundError("Record personale non trovato.")

            existing = (
                IdempotencyKey.objects.select_for_update()
                .filter(user=user, action_key=action_key)
                .first()
            )
            if existing is not None:
                return _replayed_result(existing, request_hash)

            if (
                entry.anime.episode_count is not None
                and entry.progress >= entry.anime.episode_count
            ):
                raise ProgressLimitError(
                    "Il progresso ha già raggiunto il totale noto di episodi."
                )

            entry.progress = F("progress") + 1
            entry.version = F("version") + 1
            entry.save(update_fields=["progress", "version", "updated_at"])
            entry.refresh_from_db(fields=["progress", "version", "updated_at"])

            snapshot = serialize_tracking(entry)
            sync_current_cycle(entry)
            UserActivity.objects.create(
                user=user,
                anime=entry.anime,
                event_type=UserActivity.EventType.PROGRESS_INCREMENTED,
                payload_minimal={"progress": entry.progress},
            )
            IdempotencyKey.objects.create(
                user=user,
                action_key=action_key,
                request_hash=request_hash,
                response_status=200,
                response_metadata=snapshot,
                expires_at=timezone.now() + IDEMPOTENCY_RETENTION,
            )
            return snapshot
    except IntegrityError:
        # Rara corsa tra anime diversi con la stessa chiave: la riga chiave è
        # già stata creata da un'altra richiesta; verifica hash e replay.
        existing = IdempotencyKey.objects.filter(user=user, action_key=action_key).first()
        if existing is None:
            raise
        return _replayed_result(existing, request_hash)


@transaction.atomic
def start_rewatch(
    user,
    anime_id: int,
    *,
    version: int,
    started_on: date | None = None,
) -> UserAnime:
    """Avvia un nuovo ciclo di rewatch su un titolo completato.

    Il progresso del record corrente viene azzerato esplicitamente (0), lo stato
    passa a WATCHING e il ciclo precedente resta nello storico con il suo
    progresso. Richiede la versione corrente del record.
    """
    entry = (
        UserAnime.objects.select_for_update()
        .select_related("anime")
        .filter(user=user, anime_id=anime_id)
        .first()
    )
    if entry is None:
        raise LibraryNotFoundError("Record personale non trovato.")
    if entry.version != version:
        raise VersionConflictError(entry.version)
    if entry.status != UserAnime.Status.COMPLETED:
        raise LibraryValidationError(
            "Si può iniziare un rewatch solo di un anime già completato."
        )
    # Garantisce l'esistenza del ciclo corrente prima di azzerare il record.
    sync_current_cycle(entry)
    last_number = (
        WatchCycle.objects.filter(user_anime=entry)
        .order_by("-cycle_number")
        .values_list("cycle_number", flat=True)
        .first()
        or 1
    )
    new_cycle_number = last_number + 1
    WatchCycle.objects.create(
        user_anime=entry,
        cycle_number=new_cycle_number,
        progress=0,
        started_on=started_on,
        completed_on=None,
    )
    entry.status = UserAnime.Status.WATCHING
    entry.progress = 0
    entry.started_on = started_on
    entry.completed_on = None
    entry.version = F("version") + 1
    entry.save(
        update_fields=["status", "progress", "started_on", "completed_on", "version", "updated_at"]
    )
    entry.refresh_from_db(fields=["version", "updated_at"])
    UserActivity.objects.create(
        user=user,
        anime=entry.anime,
        event_type=UserActivity.EventType.STATUS_CHANGED,
        payload_minimal={
            "from": UserAnime.Status.COMPLETED,
            "to": entry.status,
            "cycle": new_cycle_number,
        },
    )
    return entry
