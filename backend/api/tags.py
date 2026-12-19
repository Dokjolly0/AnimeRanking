from __future__ import annotations

from datetime import datetime
from typing import NoReturn

from django.http import HttpResponse
from ninja import Router, Status
from ninja.errors import HttpError
from ninja.security import SessionAuth

from api.schemas import APISchema
from apps.tags.services import (
    TagNotFoundError,
    TagsError,
    TagsValidationError,
    create_tag,
    delete_tag,
    get_entry_tags,
    list_tags,
    serialize_tag,
    set_entry_tags,
    update_tag,
)

router = Router(tags=["tags"], by_alias=True)
library_router = Router(tags=["tags"], by_alias=True)
session_auth = SessionAuth()


class TagOut(APISchema):
    id: int
    name: str
    color: str
    spoiler: bool
    created_at: datetime


class TagCreateRequest(APISchema):
    name: str
    color: str = ""
    spoiler: bool = False


class TagUpdateRequest(APISchema):
    name: str | None = None
    color: str | None = None
    spoiler: bool | None = None


class EntryTagsUpdateRequest(APISchema):
    tag_ids: list[int]


def _tag(tag) -> TagOut:
    return TagOut.model_validate(serialize_tag(tag))


def _raise_tags_error(exc: Exception) -> NoReturn:
    if isinstance(exc, TagNotFoundError):
        raise HttpError(404, "Non trovato.") from exc
    if isinstance(exc, TagsValidationError):
        raise HttpError(400, {"code": "VALIDATION_ERROR", "message": str(exc)}) from exc
    if isinstance(exc, TagsError):
        raise HttpError(400, {"code": "VALIDATION_ERROR", "message": str(exc)}) from exc
    raise exc


@router.get("/tags", response=list[TagOut], auth=session_auth)
def list_tags_view(request):
    return [_tag(tag) for tag in list_tags(request.user)]


@router.post("/tags", response={201: TagOut}, auth=session_auth)
def create_tag_view(request, payload: TagCreateRequest):
    try:
        tag = create_tag(
            request.user, name=payload.name, color=payload.color, spoiler=payload.spoiler
        )
    except TagsError as exc:
        _raise_tags_error(exc)
    return Status(201, _tag(tag))


@router.patch("/tags/{tag_id}", response=TagOut, auth=session_auth)
def update_tag_view(request, tag_id: int, payload: TagUpdateRequest):
    updates = payload.model_dump(exclude_unset=True)
    try:
        tag = update_tag(
            request.user,
            tag_id,
            **{
                key: ("" if value is None else value) if key == "color" else value
                for key, value in updates.items()
            },
        )
    except TagsError as exc:
        _raise_tags_error(exc)
    return _tag(tag)


@router.delete("/tags/{tag_id}", auth=session_auth)
def delete_tag_view(request, tag_id: int):
    try:
        delete_tag(request.user, tag_id)
    except TagsError as exc:
        _raise_tags_error(exc)
    return HttpResponse(status=204)


@library_router.get("/{anime_id}/tags", response=list[TagOut], auth=session_auth)
def get_entry_tags_view(request, anime_id: int):
    try:
        tags = get_entry_tags(request.user, anime_id)
    except TagsError as exc:
        _raise_tags_error(exc)
    return [_tag(tag) for tag in tags]


@library_router.put("/{anime_id}/tags", response=list[TagOut], auth=session_auth)
def put_entry_tags_view(request, anime_id: int, payload: EntryTagsUpdateRequest):
    try:
        tags = set_entry_tags(request.user, anime_id, payload.tag_ids)
    except TagsError as exc:
        _raise_tags_error(exc)
    return [_tag(tag) for tag in tags]
