from __future__ import annotations

import hashlib
import json
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any, NoReturn

from django.http import HttpResponse
from django.utils import timezone
from ninja import Query, Router, Status
from ninja.errors import HttpError
from ninja.security import SessionAuth
from pydantic import Field

from api.catalog import AnimeSummary, anime_summary
from api.cursor import InvalidCursorError, decode_cursor, encode_cursor
from api.rankings import RankingItemOut, ScoreScale
from api.schemas import APISchema
from apps.rankings.collections import (
    CollectionError,
    CollectionNotFoundError,
    CollectionValidationError,
    CollectionVersionConflictError,
    add_collection_item,
    create_collection,
    delete_collection,
    get_collection,
    get_collection_items,
    list_collections,
    remove_collection_item,
    reorder_collection,
    resolve_dynamic_collection,
    serialize_collection,
    update_collection,
)
from apps.rankings.models import Collection

router = Router(tags=["collections"], by_alias=True)
session_auth = SessionAuth()
RESULTS_CURSOR_SALT = "collections.results"


class CollectionCreateRequest(APISchema):
    name: str
    description: str = ""
    kind: Collection.Kind
    visibility: Collection.Visibility = Collection.Visibility.PRIVATE
    filter_config: dict[str, Any] | None = None


class CollectionUpdateRequest(APISchema):
    version: int = Field(ge=1)
    name: str | None = None
    description: str | None = None
    visibility: Collection.Visibility | None = None
    filter_config: dict[str, Any] | None = None


class CollectionItemAddRequest(APISchema):
    version: int = Field(ge=1)
    anime_id: int = Field(ge=1)


class CollectionOrderRequest(APISchema):
    version: int = Field(ge=1)
    anime_ids: list[int] = Field(default_factory=list, max_length=1000)


class CollectionItemOut(APISchema):
    anime_id: int
    position: int
    anime: AnimeSummary


class CollectionOut(APISchema):
    id: int
    name: str
    description: str
    kind: str
    visibility: str
    filter_config: dict[str, Any] | None = None
    version: int
    item_count: int
    items: list[CollectionItemOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class CollectionResultsResponse(APISchema):
    collection_id: int
    name: str
    version: int
    source: str
    scope: str
    score_scale: ScoreScale
    updated_at: datetime
    items: list[RankingItemOut]
    total: int
    next_cursor: str | None = None
    criterion_key: str | None = None
    criterion_label: str | None = None


def _collection_out(collection: Collection, *, include_items: bool = False) -> CollectionOut:
    data = serialize_collection(collection)
    items_out: list[CollectionItemOut] = []
    if include_items and collection.kind == Collection.Kind.MANUAL:
        items = get_collection_items(collection)
        items_out = [
            CollectionItemOut(
                anime_id=item.anime_id,
                position=item.position,
                anime=anime_summary(item.anime),
            )
            for item in items
        ]
        item_count = len(items)
    else:
        item_count = collection.items.count()
    data.update({"item_count": item_count, "items": items_out})
    return CollectionOut.model_validate(data)


def _raise_collection_error(exc: Exception) -> NoReturn:
    if isinstance(exc, CollectionNotFoundError):
        raise HttpError(404, "Non trovato.") from exc
    if isinstance(exc, CollectionVersionConflictError):
        raise HttpError(
            409,
            {
                "code": "VERSION_CONFLICT",
                "message": "La collezione è stata aggiornata altrove.",
                "details": {"currentVersion": exc.current_version},
            },
        ) from exc
    if isinstance(exc, CollectionValidationError):
        raise HttpError(
            400, {"code": "VALIDATION_ERROR", "message": str(exc)}
        ) from exc
    if isinstance(exc, CollectionError):
        raise HttpError(400, {"code": "VALIDATION_ERROR", "message": str(exc)}) from exc
    raise exc


def _invalid_cursor() -> HttpError:
    return HttpError(400, {"code": "INVALID_CURSOR", "message": "Cursore non valido."})


def _config_fingerprint(config: dict) -> str:
    raw = json.dumps(config, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


@router.get("", response=list[CollectionOut], auth=session_auth)
def list_collections_view(request):
    return [_collection_out(collection) for collection in list_collections(request.user)]


@router.post("", response={201: CollectionOut}, auth=session_auth)
def create_collection_view(request, payload: CollectionCreateRequest):
    try:
        collection = create_collection(
            request.user,
            name=payload.name,
            description=payload.description,
            kind=payload.kind.value,
            visibility=payload.visibility.value,
            filter_config=payload.filter_config,
        )
    except CollectionError as exc:
        _raise_collection_error(exc)
    return Status(201, _collection_out(collection, include_items=True))


@router.get("/{collection_id}", response=CollectionOut, auth=session_auth)
def get_collection_view(request, collection_id: int):
    try:
        collection = get_collection(request.user, collection_id)
    except CollectionError as exc:
        _raise_collection_error(exc)
    return _collection_out(collection, include_items=True)


@router.patch("/{collection_id}", response=CollectionOut, auth=session_auth)
def update_collection_view(request, collection_id: int, payload: CollectionUpdateRequest):
    updates = payload.model_dump(exclude_unset=True, by_alias=False)
    version = updates.pop("version")
    if "visibility" in updates and updates["visibility"] is not None:
        updates["visibility"] = updates["visibility"].value
    try:
        collection = update_collection(
            request.user, collection_id, version=version, **updates
        )
    except CollectionError as exc:
        _raise_collection_error(exc)
    return _collection_out(collection, include_items=True)


@router.delete("/{collection_id}", auth=session_auth)
def delete_collection_view(request, collection_id: int):
    try:
        delete_collection(request.user, collection_id)
    except CollectionError as exc:
        _raise_collection_error(exc)
    return HttpResponse(status=204)


@router.post("/{collection_id}/items", response=CollectionOut, auth=session_auth)
def add_collection_item_view(request, collection_id: int, payload: CollectionItemAddRequest):
    try:
        collection = add_collection_item(
            request.user,
            collection_id,
            version=payload.version,
            anime_id=payload.anime_id,
        )
    except CollectionError as exc:
        _raise_collection_error(exc)
    return _collection_out(collection, include_items=True)


@router.delete("/{collection_id}/items/{anime_id}", response=CollectionOut, auth=session_auth)
def remove_collection_item_view(
    request,
    collection_id: int,
    anime_id: int,
    version: int = Query(..., ge=1),  # noqa: B008
):
    try:
        collection = remove_collection_item(
            request.user, collection_id, anime_id, version=version
        )
    except CollectionError as exc:
        _raise_collection_error(exc)
    return _collection_out(collection, include_items=True)


@router.put("/{collection_id}/order", response=CollectionOut, auth=session_auth)
def reorder_collection_view(request, collection_id: int, payload: CollectionOrderRequest):
    try:
        collection = reorder_collection(
            request.user,
            collection_id,
            version=payload.version,
            anime_ids=payload.anime_ids,
        )
    except CollectionError as exc:
        _raise_collection_error(exc)
    return _collection_out(collection, include_items=True)


@router.get(
    "/{collection_id}/results", response=CollectionResultsResponse, auth=session_auth
)
def collection_results_view(
    request,
    collection_id: int,
    limit: int = Query(default=20, ge=1, le=50),  # noqa: B008
    cursor: str | None = Query(default=None),  # noqa: B008
):
    try:
        collection = get_collection(request.user, collection_id)
    except CollectionError as exc:
        _raise_collection_error(exc)
    if collection.kind != Collection.Kind.DYNAMIC or not collection.filter_config:
        raise HttpError(
            400,
            {
                "code": "VALIDATION_ERROR",
                "message": "La collezione non è dinamica: usare la lista elementi.",
            },
        )
    config = collection.filter_config
    fingerprint = _config_fingerprint(config)
    source = config["source"]
    after: dict | None = None
    if cursor:
        try:
            payload = decode_cursor(cursor, salt=RESULTS_CURSOR_SALT)
        except InvalidCursorError as exc:
            raise _invalid_cursor() from exc
        if (
            payload.get("v") != 1
            or payload.get("collection_id") != collection.pk
            or payload.get("version") != collection.version
            or payload.get("config") != fingerprint
            or payload.get("source") != source
            or not isinstance(payload.get("offset"), int)
            or payload.get("offset", -1) < 0
        ):
            raise _invalid_cursor()
        if source in ("personal", "criterion"):
            if not (
                isinstance(payload.get("score_tenths"), int)
                and isinstance(payload.get("title_key"), str)
                and isinstance(payload.get("anime_id"), int)
            ):
                raise _invalid_cursor()
            after = {
                "offset": payload["offset"],
                "score_tenths": payload["score_tenths"],
                "title_key": payload["title_key"],
                "anime_id": payload["anime_id"],
            }
        elif source == "difference":
            if not (
                isinstance(payload.get("difference"), str)
                and isinstance(payload.get("title_key"), str)
                and isinstance(payload.get("anime_id"), int)
            ):
                raise _invalid_cursor()
            try:
                Decimal(payload["difference"])
            except InvalidOperation as exc:
                raise _invalid_cursor() from exc
            after = {
                "offset": payload["offset"],
                "difference": payload["difference"],
                "title_key": payload["title_key"],
                "anime_id": payload["anime_id"],
            }
        elif source in ("friends", "community"):
            counter_key = "friends_count" if source == "friends" else "contributor_count"
            if not (
                isinstance(payload.get("sum_tenths"), int)
                and isinstance(payload.get(counter_key), int)
                and payload.get(counter_key, 0) >= 1
                and isinstance(payload.get("title_key"), str)
                and isinstance(payload.get("anime_id"), int)
            ):
                raise _invalid_cursor()
            after = {
                "offset": payload["offset"],
                "sum_tenths": payload["sum_tenths"],
                counter_key: payload[counter_key],
                "title_key": payload["title_key"],
                "anime_id": payload["anime_id"],
            }
        else:
            if not (
                isinstance(payload.get("normalized_score"), str)
                and isinstance(payload.get("vote_key"), int)
                and isinstance(payload.get("title_key"), str)
                and isinstance(payload.get("anime_id"), int)
            ):
                raise _invalid_cursor()
            try:
                Decimal(payload["normalized_score"])
            except InvalidOperation as exc:
                raise _invalid_cursor() from exc
            after = {
                "offset": payload["offset"],
                "normalized_score": payload["normalized_score"],
                "vote_key": payload["vote_key"],
                "title_key": payload["title_key"],
                "anime_id": payload["anime_id"],
            }
    try:
        result, criterion = resolve_dynamic_collection(
            request.user, collection, limit=limit, after=after
        )
    except CollectionError as exc:
        _raise_collection_error(exc)

    next_cursor = None
    if result.next_payload is not None:
        next_cursor = encode_cursor(
            {
                "v": 1,
                "collection_id": collection.pk,
                "version": collection.version,
                "config": fingerprint,
                "source": source,
                **result.next_payload,
            },
            salt=RESULTS_CURSOR_SALT,
        )
    return CollectionResultsResponse(
        collection_id=collection.pk,
        name=collection.name,
        version=collection.version,
        source=source,
        scope=result.scope,
        score_scale=(
            ScoreScale(min=-10, max=10) if source == "difference" else ScoreScale()
        ),
        updated_at=timezone.now(),
        items=[RankingItemOut.model_validate(item) for item in result.items],
        total=result.total,
        next_cursor=next_cursor,
        criterion_key=criterion.key if criterion is not None else None,
        criterion_label=criterion.label if criterion is not None else None,
    )
