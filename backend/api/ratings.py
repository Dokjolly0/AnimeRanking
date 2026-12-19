from __future__ import annotations

from datetime import datetime
from typing import Any, NoReturn

from django.http import HttpResponse
from ninja import Router
from ninja.errors import HttpError
from ninja.security import SessionAuth

from api.schemas import APISchema
from apps.library.services import LibraryError, LibraryNotFoundError
from apps.ratings.models import Review
from apps.ratings.services import (
    RatingsError,
    RatingsValidationError,
    ReviewNotFoundError,
    ReviewValidationError,
    criteria_queryset,
    delete_review,
    get_review,
    serialize_review,
    serialize_secondary_ratings,
    set_review,
    set_secondary_ratings,
)

router = Router(tags=["ratings"], by_alias=True)
library_router = Router(tags=["ratings"], by_alias=True)
session_auth = SessionAuth()


class RatingCriterionOut(APISchema):
    key: str
    label: str


class SecondaryRatingItemOut(APISchema):
    criterion_key: str
    label: str
    applicable: bool
    score: float | None = None


class SecondaryRatingsOut(APISchema):
    anime_id: int
    items: list[SecondaryRatingItemOut]
    average_score: float | None = None
    compiled_count: int


class SecondaryRatingsUpdateRequest(APISchema):
    scores: dict[str, Any]


class ReviewOut(APISchema):
    body: str
    spoiler: bool
    visibility: str
    created_at: datetime
    updated_at: datetime


class ReviewUpdateRequest(APISchema):
    body: str
    spoiler: bool = False
    visibility: Review.Visibility = Review.Visibility.PRIVATE


def _raise_ratings_error(exc: Exception) -> NoReturn:
    if isinstance(exc, (LibraryNotFoundError, ReviewNotFoundError)):
        raise HttpError(404, "Non trovato.") from exc
    if isinstance(
        exc, (RatingsValidationError, ReviewValidationError, LibraryError)
    ):
        raise HttpError(400, {"code": "VALIDATION_ERROR", "message": str(exc)}) from exc
    raise exc


@library_router.get("/{anime_id}/review", response=ReviewOut, auth=session_auth)
def get_review_view(request, anime_id: int):
    try:
        review = get_review(request.user, anime_id)
    except (LibraryError, RatingsError) as exc:
        _raise_ratings_error(exc)
    return ReviewOut.model_validate(serialize_review(review))


@library_router.put("/{anime_id}/review", response=ReviewOut, auth=session_auth)
def put_review_view(request, anime_id: int, payload: ReviewUpdateRequest):
    try:
        review = set_review(
            request.user,
            anime_id,
            body=payload.body,
            spoiler=payload.spoiler,
            visibility=payload.visibility.value,
        )
    except (LibraryError, RatingsError) as exc:
        _raise_ratings_error(exc)
    return ReviewOut.model_validate(serialize_review(review))


@library_router.delete("/{anime_id}/review", auth=session_auth)
def delete_review_view(request, anime_id: int):
    try:
        delete_review(request.user, anime_id)
    except (LibraryError, RatingsError) as exc:
        _raise_ratings_error(exc)
    return HttpResponse(status=204)


@router.get("/rating-criteria", response=list[RatingCriterionOut], auth=session_auth)
def list_rating_criteria(request):
    return [
        RatingCriterionOut(key=criterion.key, label=criterion.label)
        for criterion in criteria_queryset()
    ]


@library_router.get(
    "/{anime_id}/secondary-ratings", response=SecondaryRatingsOut, auth=session_auth
)
def get_secondary_ratings_view(request, anime_id: int):
    try:
        data = serialize_secondary_ratings(request.user, anime_id)
    except (LibraryError, RatingsError) as exc:
        _raise_ratings_error(exc)
    return SecondaryRatingsOut.model_validate(data)


@library_router.put(
    "/{anime_id}/secondary-ratings", response=SecondaryRatingsOut, auth=session_auth
)
def put_secondary_ratings_view(request, anime_id: int, payload: SecondaryRatingsUpdateRequest):
    try:
        data = set_secondary_ratings(request.user, anime_id, payload.scores)
    except (LibraryError, RatingsError) as exc:
        _raise_ratings_error(exc)
    return SecondaryRatingsOut.model_validate(data)
