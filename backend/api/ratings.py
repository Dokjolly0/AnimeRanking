from __future__ import annotations

from typing import Any, NoReturn

from ninja import Router
from ninja.errors import HttpError
from ninja.security import SessionAuth

from api.schemas import APISchema
from apps.library.services import LibraryError, LibraryNotFoundError
from apps.ratings.services import (
    RatingsError,
    RatingsValidationError,
    criteria_queryset,
    serialize_secondary_ratings,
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


def _raise_ratings_error(exc: Exception) -> NoReturn:
    if isinstance(exc, LibraryNotFoundError):
        raise HttpError(404, "Non trovato.") from exc
    if isinstance(exc, (RatingsValidationError, LibraryError)):
        raise HttpError(400, {"code": "VALIDATION_ERROR", "message": str(exc)}) from exc
    raise exc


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
