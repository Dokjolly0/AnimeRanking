from __future__ import annotations

from datetime import datetime
from typing import NoReturn

from ninja import Router, Status
from ninja.errors import HttpError
from ninja.security import SessionAuth
from pydantic import Field

from api.schemas import APISchema
from apps.social import community, graph, reports
from apps.social.services import SocialError

anime_router = Router(tags=["community"], by_alias=True)
router = Router(tags=["community"], by_alias=True)
session_auth = SessionAuth()


class FriendRatingOut(APISchema):
    username: str
    display_name: str
    avatar_url: str | None = None
    score: float


class FriendRatingsOut(APISchema):
    anime_id: int
    items: list[FriendRatingOut]


class CommunityRatingOut(APISchema):
    anime_id: int
    enabled: bool
    threshold: int
    sufficient: bool
    eligible_count: int | None = None
    average_score: float | None = None


class CompareItemOut(APISchema):
    anime_id: int
    title: str
    title_original: str = ""
    my_score: float
    their_score: float
    difference: float


class CompareOut(APISchema):
    username: str
    display_name: str
    common_count: int
    average_difference: float | None = None
    affinity: float | None = None
    affinity_min_common: int
    items: list[CompareItemOut]


class ReportCreateRequest(APISchema):
    target_type: str
    target_id: int = Field(ge=1)
    reason: str = Field(min_length=1, max_length=1000)


class ReportOut(APISchema):
    id: int
    target_type: str
    target_id: int
    reason: str
    status: str
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None = None


def _raise_error(exc: Exception) -> NoReturn:
    if isinstance(exc, (graph.GraphNotFoundError, reports.ReportNotFoundError)):
        raise HttpError(404, {"code": "NOT_FOUND", "message": str(exc)}) from exc
    if isinstance(exc, (graph.GraphPermissionError, reports.ReportPermissionError)):
        raise HttpError(403, {"code": "FORBIDDEN", "message": str(exc)}) from exc
    if isinstance(exc, (graph.GraphError, reports.ReportError)):
        raise HttpError(400, {"code": "VALIDATION_ERROR", "message": str(exc)}) from exc
    if isinstance(exc, SocialError):
        raise HttpError(400, {"code": "VALIDATION_ERROR", "message": str(exc)}) from exc
    raise exc


@anime_router.get(
    "/{anime_id}/friends-ratings", response=FriendRatingsOut, auth=session_auth
)
def anime_friend_ratings_view(request, anime_id: int):
    try:
        items = community.get_friend_ratings_for_anime(request.user, anime_id)
    except graph.GraphError as exc:
        _raise_error(exc)
    return FriendRatingsOut(
        anime_id=anime_id,
        items=[FriendRatingOut.model_validate(item) for item in items],
    )


@anime_router.get(
    "/{anime_id}/community-rating", response=CommunityRatingOut, auth=session_auth
)
def anime_community_rating_view(request, anime_id: int):
    try:
        data = community.get_community_rating(anime_id)
    except graph.GraphError as exc:
        _raise_error(exc)
    return CommunityRatingOut.model_validate(data)


@router.get("/users/{username}/compare", response=CompareOut, auth=session_auth)
def compare_users_view(request, username: str):
    try:
        data = community.compare_users(request.user, username)
    except graph.GraphError as exc:
        _raise_error(exc)
    return CompareOut.model_validate(data)


@router.post("/reports", response={201: ReportOut}, auth=session_auth)
def create_report_view(request, payload: ReportCreateRequest):
    try:
        report = reports.create_report(
            request.user,
            target_type=payload.target_type,
            target_id=payload.target_id,
            reason=payload.reason,
        )
    except graph.GraphError as exc:
        _raise_error(exc)
    return Status(201, ReportOut.model_validate(reports.serialize_report(report)))
