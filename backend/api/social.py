from __future__ import annotations

from datetime import date, datetime
from typing import NoReturn

from django.contrib.auth import get_user_model
from django.http import HttpResponse
from ninja import Query, Router, Status
from ninja.errors import HttpError
from ninja.security import SessionAuth

from api.schemas import APISchema
from apps.social import graph
from apps.social.models import Visibility
from apps.social.profile import build_profile
from apps.social.services import SocialError

me_router = Router(tags=["privacy"], by_alias=True)
router = Router(tags=["social"], by_alias=True)
session_auth = SessionAuth()


class PrivacyOut(APISchema):
    profile_visibility: str
    ratings_visibility: str
    lists_visibility: str
    watchlist_visibility: str
    stats_visibility: str
    reviews_visibility: str
    rankings_visibility: str
    profile_searchable: bool
    aggregate_contribution: bool
    updated_at: datetime


class PrivacyUpdateRequest(APISchema):
    profile_visibility: Visibility | None = None
    ratings_visibility: Visibility | None = None
    lists_visibility: Visibility | None = None
    watchlist_visibility: Visibility | None = None
    stats_visibility: Visibility | None = None
    reviews_visibility: Visibility | None = None
    rankings_visibility: Visibility | None = None
    profile_searchable: bool | None = None
    aggregate_contribution: bool | None = None


class UserCardOut(APISchema):
    username: str
    display_name: str
    avatar_url: str | None = None


class UserSearchOut(APISchema):
    items: list[UserCardOut]


class FriendOut(APISchema):
    friendship_id: int
    user: UserCardOut
    since: datetime


class FriendRequestOut(APISchema):
    id: int
    user: UserCardOut
    created_at: datetime


class FriendRequestsOut(APISchema):
    incoming: list[FriendRequestOut]
    outgoing: list[FriendRequestOut]


class UsernameRequest(APISchema):
    username: str


class FriendRequestSentOut(APISchema):
    id: int
    status: str
    user: UserCardOut
    created_at: datetime


class BlockOut(APISchema):
    user: UserCardOut
    created_at: datetime


class SharedRatingOut(APISchema):
    anime_id: int
    title: str
    title_original: str = ""
    score: float


class SharedListEntryOut(APISchema):
    anime_id: int
    title: str
    title_original: str = ""
    status: str
    progress: int
    episode_count: int | None = None
    started_on: date | None = None
    completed_on: date | None = None


class SharedWatchlistEntryOut(APISchema):
    anime_id: int
    title: str
    title_original: str = ""
    priority: str
    updated_at: datetime


class SharedGenreOut(APISchema):
    slug: str
    display_name: str


class SharedGenrePrefOut(APISchema):
    genre: SharedGenreOut
    rated_count: int
    average_score: float


class SharedScoreBucketOut(APISchema):
    score: float
    count: int


class SharedMostWatchedOut(APISchema):
    genre: SharedGenreOut
    completed_count: int


class SharedCommunityComparisonOut(APISchema):
    compared_count: int
    above_count: int
    below_count: int
    equal_count: int
    average_difference: float | None = None


class SharedStatsOut(APISchema):
    counts: dict[str, int]
    episodes_watched: int
    estimated_minutes: int
    entries_without_duration: int
    average_score: float | None = None
    score_distribution: list[SharedScoreBucketOut]
    qualified_genre_preferences: list[SharedGenrePrefOut]
    most_watched_genre: SharedMostWatchedOut | None = None
    community_comparison: SharedCommunityComparisonOut
    average_completion_days: float | None = None
    completion_samples: int


class SharedReviewOut(APISchema):
    id: int
    anime_id: int
    title: str
    body: str
    spoiler: bool
    updated_at: datetime


class SharedCollectionItemOut(APISchema):
    rank: int
    anime_id: int
    title: str
    personal_score: float | None = None
    external_score: float | None = None
    difference: float | None = None
    external_provider: str | None = None
    friends_score: float | None = None
    community_score: float | None = None


class SharedCollectionOut(APISchema):
    id: int
    name: str
    description: str
    kind: str
    scope: str | None = None
    items: list[SharedCollectionItemOut]
    updated_at: datetime


class ProfileOut(APISchema):
    username: str
    display_name: str
    avatar_url: str | None = None
    is_self: bool
    relation: str
    friendship_id: int | None = None
    ratings: list[SharedRatingOut] | None = None
    lists: list[SharedListEntryOut] | None = None
    watchlist: list[SharedWatchlistEntryOut] | None = None
    stats: SharedStatsOut | None = None
    reviews: list[SharedReviewOut] | None = None
    collections: list[SharedCollectionOut] | None = None


def _raise_graph_error(exc: Exception) -> NoReturn:
    if isinstance(exc, graph.GraphNotFoundError):
        raise HttpError(404, {"code": "NOT_FOUND", "message": str(exc)}) from exc
    if isinstance(exc, graph.GraphPermissionError):
        raise HttpError(403, {"code": "FORBIDDEN", "message": str(exc)}) from exc
    if isinstance(exc, (graph.GraphValidationError, graph.GraphError, SocialError)):
        raise HttpError(400, {"code": "VALIDATION_ERROR", "message": str(exc)}) from exc
    raise exc


@me_router.get("/privacy", response=PrivacyOut, auth=session_auth)
def get_privacy_view(request):
    return PrivacyOut.model_validate(graph.serialize_privacy(graph.get_privacy(request.user)))


@me_router.patch("/privacy", response=PrivacyOut, auth=session_auth)
def update_privacy_view(request, payload: PrivacyUpdateRequest):
    updates = payload.model_dump(exclude_unset=True, by_alias=False)
    for key, value in list(updates.items()):
        if value is None:
            raise HttpError(
                400,
                {
                    "code": "VALIDATION_ERROR",
                    "message": f"Il campo {key} non può essere nullo.",
                },
            )
        if isinstance(value, Visibility):
            updates[key] = value.value
    try:
        privacy = graph.update_privacy(request.user, updates)
    except graph.GraphError as exc:
        _raise_graph_error(exc)
    return PrivacyOut.model_validate(graph.serialize_privacy(privacy))


@router.get("/users/search", response=UserSearchOut, auth=session_auth)
def search_users_view(
    request,
    q: str = Query(default="", max_length=100),  # noqa: B008
    limit: int = Query(default=20, ge=1, le=50),  # noqa: B008
):
    users = graph.search_profiles(request.user, q, limit=limit)
    return UserSearchOut(
        items=[UserCardOut.model_validate(graph.serialize_user_card(user)) for user in users]
    )


@router.get("/users/{username}", response=ProfileOut, auth=session_auth)
def user_profile_view(request, username: str):
    try:
        data = build_profile(request.user, username)
    except graph.GraphError as exc:
        _raise_graph_error(exc)
    return ProfileOut.model_validate(data)


@router.get("/friends", response=list[FriendOut], auth=session_auth)
def list_friends_view(request):
    rows = graph.list_friends(request.user)
    for row in rows:
        row["friendship_id"] = int(row["friendship_id"])
    return [FriendOut.model_validate(row) for row in rows]


@router.get("/friends/requests", response=FriendRequestsOut, auth=session_auth)
def list_friend_requests_view(request):
    return FriendRequestsOut.model_validate(graph.list_friend_requests(request.user))


@router.post("/friends/requests", response={201: FriendRequestSentOut}, auth=session_auth)
def send_friend_request_view(request, payload: UsernameRequest):
    try:
        friendship = graph.send_friend_request(request.user, payload.username)
    except graph.GraphError as exc:
        _raise_graph_error(exc)
    target_id = friendship.other_user_id(request.user.pk)
    target = get_user_model().objects.get(pk=target_id)

    return Status(
        201,
        FriendRequestSentOut(
            id=friendship.pk,
            status=friendship.status,
            user=UserCardOut.model_validate(graph.serialize_user_card(target)),
            created_at=friendship.created_at,
        ),
    )


@router.post("/friends/requests/{request_id}/accept", response=FriendRequestsOut, auth=session_auth)
def accept_friend_request_view(request, request_id: int):
    try:
        graph.accept_friend_request(request.user, request_id)
    except graph.GraphError as exc:
        _raise_graph_error(exc)
    return FriendRequestsOut.model_validate(graph.list_friend_requests(request.user))


@router.post("/friends/requests/{request_id}/reject", auth=session_auth)
def reject_friend_request_view(request, request_id: int):
    try:
        graph.reject_friend_request(request.user, request_id)
    except graph.GraphError as exc:
        _raise_graph_error(exc)
    return HttpResponse(status=204)


@router.delete("/friends/{friendship_id}", auth=session_auth)
def remove_friendship_view(request, friendship_id: int):
    try:
        graph.remove_friendship(request.user, friendship_id)
    except graph.GraphError as exc:
        _raise_graph_error(exc)
    return HttpResponse(status=204)


@router.get("/blocks", response=list[BlockOut], auth=session_auth)
def list_blocks_view(request):
    rows = []
    for block in graph.list_blocks(request.user):
        rows.append(
            {
                "user": graph.serialize_user_card(block.blocked),
                "created_at": block.created_at.isoformat(),
            }
        )
    return [BlockOut.model_validate(row) for row in rows]


@router.post("/blocks", response={201: BlockOut}, auth=session_auth)
def block_user_view(request, payload: UsernameRequest):
    try:
        block = graph.block_user(request.user, payload.username)
    except graph.GraphError as exc:
        _raise_graph_error(exc)

    return Status(
        201,
        BlockOut.model_validate(
            {
                "user": graph.serialize_user_card(block.blocked),
                "created_at": block.created_at.isoformat(),
            }
        ),
    )


@router.delete("/blocks/{username}", auth=session_auth)
def unblock_user_view(request, username: str):
    try:
        graph.unblock_user(request.user, username)
    except graph.GraphError as exc:
        _raise_graph_error(exc)
    return HttpResponse(status=204)
