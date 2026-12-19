from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import NoReturn

from django.db.models import Prefetch, Q
from django.http import HttpResponse
from ninja import Query, Router, Status
from ninja.errors import HttpError
from ninja.security import SessionAuth
from pydantic import Field, field_validator, model_validator

from api.catalog import AnimeSummary, anime_summary
from api.cursor import InvalidCursorError, decode_cursor, encode_cursor
from api.schemas import APISchema
from apps.catalog.models import Genre
from apps.library.models import UserAnime, WatchCycle
from apps.library.services import (
    LibraryError,
    LibraryNotFoundError,
    LibraryValidationError,
    VersionConflictError,
    create_library_entry,
    delete_library_entry,
    increment_progress,
    serialize_tracking,
    start_rewatch,
    update_library_entry,
)
from apps.tags.filters import (
    TagFilterError,
    apply_entry_tag_filters,
    parse_spoiler_tags,
    parse_tag_ids,
    parse_tag_mode,
    validate_owned_tag_ids,
)

router = Router(tags=["library"], by_alias=True)
session_auth = SessionAuth()
LIST_CURSOR_SALT = "library.list"


def _validate_score(value):
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError("Voto non valido.")
    raw = str(value).strip().replace(",", ".")
    if not raw:
        raise ValueError("Voto non valido.")
    try:
        score = Decimal(raw)
    except InvalidOperation as exc:
        raise ValueError("Voto non valido.") from exc
    if not score.is_finite():
        raise ValueError("Voto non valido.")
    if score != score.quantize(Decimal("0.1")):
        raise ValueError("Il voto può avere al massimo una cifra decimale.")
    if score < Decimal("1.0") or score > Decimal("10.0"):
        raise ValueError("Il voto deve essere compreso tra 1,0 e 10,0.")
    return score


class LibraryCreateRequest(APISchema):
    status: UserAnime.Status = UserAnime.Status.PLANNING
    progress: int = Field(default=0, ge=0)
    score: Decimal | None = None
    favorite: bool = False
    priority: UserAnime.Priority = UserAnime.Priority.NORMAL
    started_on: date | None = None
    completed_on: date | None = None
    private_note: str = Field(default="", max_length=5000)

    @field_validator("score", mode="before")
    @classmethod
    def validate_score(cls, value):
        return _validate_score(value)

    @model_validator(mode="after")
    def dates_consistent(self):
        if self.started_on and self.completed_on and self.completed_on < self.started_on:
            raise ValueError("La data di completamento non può precedere la data di inizio.")
        return self


class LibraryUpdateRequest(APISchema):
    version: int = Field(ge=1)
    status: UserAnime.Status | None = None
    progress: int | None = Field(default=None, ge=0)
    score: Decimal | None = None
    favorite: bool | None = None
    priority: UserAnime.Priority | None = None
    started_on: date | None = None
    completed_on: date | None = None
    private_note: str | None = Field(default=None, max_length=5000)

    @field_validator("score", mode="before")
    @classmethod
    def validate_score(cls, value):
        return _validate_score(value)


class TrackingOut(APISchema):
    id: int
    anime_id: int
    status: str
    progress: int
    score: float | None = None
    favorite: bool
    priority: str
    started_on: date | None = None
    completed_on: date | None = None
    private_note: str
    version: int
    created_at: datetime
    updated_at: datetime


class LibraryItemOut(TrackingOut):
    anime: AnimeSummary


class LibraryListResponse(APISchema):
    items: list[LibraryItemOut]
    total: int
    next_cursor: str | None = None


class WatchCycleOut(APISchema):
    id: int
    cycle_number: int
    progress: int
    started_on: date | None = None
    completed_on: date | None = None


class WatchCyclesOut(APISchema):
    anime_id: int
    current_cycle_number: int
    total_episodes_watched: int
    cycles: list[WatchCycleOut]
    entry: TrackingOut


class RewatchStartRequest(APISchema):
    version: int = Field(ge=1)
    started_on: date | None = None


def _raise_domain_error(exc: LibraryError) -> NoReturn:
    if isinstance(exc, LibraryNotFoundError):
        raise HttpError(404, "Non trovato.")
    if isinstance(exc, VersionConflictError):
        raise HttpError(
            409,
            {
                "code": "VERSION_CONFLICT",
                "message": "Il titolo è stato aggiornato in un'altra scheda.",
                "details": {"currentVersion": exc.current_version},
            },
        )
    if isinstance(exc, LibraryValidationError):
        raise HttpError(400, {"code": "VALIDATION_ERROR", "message": str(exc)})
    from apps.library.services import IdempotencyKeyReuseError, ProgressLimitError

    if isinstance(exc, IdempotencyKeyReuseError):
        raise HttpError(
            409, {"code": "IDEMPOTENCY_KEY_REUSED", "message": str(exc)}
        )
    if isinstance(exc, ProgressLimitError):
        raise HttpError(409, {"code": "PROGRESS_LIMIT_REACHED", "message": str(exc)})
    raise exc


def _tracking(entry: UserAnime) -> TrackingOut:
    return TrackingOut.model_validate(serialize_tracking(entry))


@router.get("/{anime_id}", response=TrackingOut, auth=session_auth)
def get_library_entry(request, anime_id: int):
    entry = UserAnime.objects.filter(user=request.user, anime_id=anime_id).first()
    if entry is None:
        raise HttpError(404, "Non trovato.")
    return _tracking(entry)


@router.put("/{anime_id}", response={200: TrackingOut, 201: TrackingOut}, auth=session_auth)
def put_library_entry(request, anime_id: int, payload: LibraryCreateRequest):
    try:
        entry, created = create_library_entry(
            request.user,
            anime_id,
            status=payload.status.value,
            progress=payload.progress,
            score=payload.score,
            favorite=payload.favorite,
            priority=payload.priority.value,
            started_on=payload.started_on,
            completed_on=payload.completed_on,
            private_note=payload.private_note,
        )
    except LibraryError as exc:
        _raise_domain_error(exc)
    return Status(201 if created else 200, _tracking(entry))


@router.patch("/{anime_id}", response=TrackingOut, auth=session_auth)
def patch_library_entry(request, anime_id: int, payload: LibraryUpdateRequest):
    updates = payload.model_dump(exclude_unset=True, by_alias=False)
    version = updates.pop("version")
    for required_field in ("status", "progress", "favorite", "priority"):
        if required_field in updates and updates[required_field] is None:
            raise HttpError(
                400,
                {
                    "code": "VALIDATION_ERROR",
                    "message": f"Il campo {required_field} non può essere nullo.",
                },
            )
    # Le enum Pydantic sono TextChoices: passarne il valore stringa al service.
    for enum_field in ("status", "priority"):
        if enum_field in updates and updates[enum_field] is not None:
            updates[enum_field] = updates[enum_field].value
    try:
        entry = update_library_entry(request.user, anime_id, version=version, **updates)
    except LibraryError as exc:
        _raise_domain_error(exc)
    return _tracking(entry)


@router.post("/{anime_id}/progress", response=TrackingOut, auth=session_auth)
def post_progress(request, anime_id: int):
    idempotency_key = request.headers.get("Idempotency-Key", "")
    try:
        snapshot = increment_progress(
            request.user, anime_id, idempotency_key=idempotency_key
        )
    except LibraryError as exc:
        _raise_domain_error(exc)
    return TrackingOut.model_validate(snapshot)


def _watch_cycles_out(entry: UserAnime) -> WatchCyclesOut:
    cycles = list(
        WatchCycle.objects.filter(user_anime=entry).order_by("cycle_number", "id")
    )
    return WatchCyclesOut(
        anime_id=entry.anime_id,
        current_cycle_number=max((cycle.cycle_number for cycle in cycles), default=1),
        total_episodes_watched=sum(cycle.progress for cycle in cycles),
        cycles=[WatchCycleOut.model_validate(cycle, from_attributes=True) for cycle in cycles],
        entry=_tracking(entry),
    )


@router.get("/{anime_id}/cycles", response=WatchCyclesOut, auth=session_auth)
def get_watch_cycles_view(request, anime_id: int):
    entry = (
        UserAnime.objects.filter(user=request.user, anime_id=anime_id).first()
    )
    if entry is None:
        raise HttpError(404, "Non trovato.")
    return _watch_cycles_out(entry)


@router.post("/{anime_id}/cycles", response=WatchCyclesOut, auth=session_auth)
def start_rewatch_view(request, anime_id: int, payload: RewatchStartRequest):
    try:
        entry = start_rewatch(
            request.user,
            anime_id,
            version=payload.version,
            started_on=payload.started_on,
        )
    except LibraryError as exc:
        _raise_domain_error(exc)
    return _watch_cycles_out(entry)


@router.delete("/{anime_id}", auth=session_auth)
def delete_library_entry_view(request, anime_id: int):
    try:
        delete_library_entry(request.user, anime_id)
    except LibraryError as exc:
        _raise_domain_error(exc)
    return HttpResponse(status=204)


def _library_queryset(user):
    return (
        UserAnime.objects.filter(user=user)
        .select_related("anime")
        .prefetch_related(
            Prefetch("anime__genres", queryset=Genre.objects.order_by("display_name"))
        )
    )


def library_item(entry: UserAnime) -> LibraryItemOut:
    data = serialize_tracking(entry)
    data["anime"] = anime_summary(entry.anime)
    return LibraryItemOut.model_validate(data)


def _invalid_cursor() -> HttpError:
    return HttpError(400, {"code": "INVALID_CURSOR", "message": "Cursore non valido."})


@router.get("", response=LibraryListResponse, auth=session_auth)
def list_library(
    request,
    status: UserAnime.Status | None = Query(default=None),  # noqa: B008
    favorite: bool | None = Query(default=None),  # noqa: B008
    tags: str | None = Query(default=None, max_length=200),  # noqa: B008
    tag_mode: str = Query(default="all", alias="tagMode", max_length=10),  # noqa: B008
    spoiler_tags: str = Query(default="include", alias="spoilerTags", max_length=10),  # noqa: B008
    limit: int = Query(default=20, ge=1, le=50),  # noqa: B008
    cursor: str | None = Query(default=None),  # noqa: B008
):
    try:
        tag_ids = parse_tag_ids(tags)
        tag_mode_value = parse_tag_mode(tag_mode)
        spoiler_tags_value = parse_spoiler_tags(spoiler_tags)
        validate_owned_tag_ids(request.user, tag_ids)
    except TagFilterError as exc:
        raise HttpError(400, {"code": "VALIDATION_ERROR", "message": str(exc)}) from exc
    queryset = _library_queryset(request.user)
    if status is not None:
        queryset = queryset.filter(status=status.value)
    if favorite is not None:
        queryset = queryset.filter(favorite=favorite)
    queryset = apply_entry_tag_filters(
        queryset,
        tag_ids=tag_ids,
        tag_mode=tag_mode_value,
        spoiler_tags=spoiler_tags_value,
    )
    total = queryset.count()

    filter_signature = (
        f"status={status.value if status is not None else ''}"
        f"&favorite={favorite if favorite is not None else ''}"
        f"&tags={','.join(map(str, tag_ids))}"
        f"&tagMode={tag_mode_value}"
        f"&spoilerTags={spoiler_tags_value}"
    )
    if cursor:
        try:
            payload = decode_cursor(cursor, salt=LIST_CURSOR_SALT)
        except InvalidCursorError as exc:
            raise _invalid_cursor() from exc
        if (
            payload.get("v") != 1
            or payload.get("sort") != "-updated_at"
            or payload.get("filters") != filter_signature
            or not isinstance(payload.get("id"), int)
            or not isinstance(payload.get("updated_at"), str)
        ):
            raise _invalid_cursor()
        try:
            last_updated = datetime.fromisoformat(payload["updated_at"])
        except ValueError as exc:
            raise _invalid_cursor() from exc
        queryset = queryset.filter(
            Q(updated_at__lt=last_updated)
            | Q(updated_at=last_updated, id__lt=payload["id"])
        )

    rows = list(queryset.order_by("-updated_at", "-id")[: limit + 1])
    has_more = len(rows) > limit
    rows = rows[:limit]
    next_cursor = None
    if has_more and rows:
        last = rows[-1]
        next_cursor = encode_cursor(
            {
                "v": 1,
                "sort": "-updated_at",
                "filters": filter_signature,
                "updated_at": last.updated_at.isoformat(),
                "id": last.pk,
            },
            salt=LIST_CURSOR_SALT,
        )
    return LibraryListResponse(
        items=[library_item(entry) for entry in rows],
        total=total,
        next_cursor=next_cursor,
    )
