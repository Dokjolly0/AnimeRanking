from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import NoReturn

from django.utils import timezone
from ninja import Query, Router
from ninja.errors import HttpError
from ninja.security import SessionAuth

from api.cursor import InvalidCursorError, decode_cursor, encode_cursor
from api.schemas import APISchema
from apps.catalog.models import Anime
from apps.library.models import UserAnime
from apps.rankings.services import (
    RankingValidationError,
    filters_fingerprint,
    get_criterion_ranking,
    get_external_ranking,
    get_personal_ranking,
    normalize_genre_slugs,
)
from apps.ratings.models import RatingCriterion
from apps.tags.filters import (
    TagFilterError,
    parse_spoiler_tags,
    parse_tag_ids,
    parse_tag_mode,
    validate_owned_tag_ids,
)

router = Router(tags=["rankings"], by_alias=True)
session_auth = SessionAuth()
CURSOR_SALT = "rankings"


class ScoreScale(APISchema):
    min: int = 1
    max: int = 10


class RankingItemOut(APISchema):
    anime_id: int
    rank: int
    title: str
    title_original: str = ""
    format: str
    start_date: date | None = None
    personal_score: float | None = None
    external_score: float | None = None
    external_provider: str | None = None
    external_vote_count: int | None = None
    criterion_key: str | None = None
    criterion_score: float | None = None


class RankingResponse(APISchema):
    source: str
    scope: str
    score_scale: ScoreScale
    updated_at: datetime
    items: list[RankingItemOut]
    total: int
    next_cursor: str | None = None
    criterion_key: str | None = None
    criterion_label: str | None = None


def _raise_ranking_error(exc: RankingValidationError) -> NoReturn:
    raise HttpError(400, {"code": "VALIDATION_ERROR", "message": str(exc)}) from exc


def _invalid_cursor() -> HttpError:
    return HttpError(400, {"code": "INVALID_CURSOR", "message": "Cursore non valido."})


@router.get("", response=RankingResponse, auth=session_auth)
def rankings_view(
    request,
    source: str = Query(default="personal", max_length=30),  # noqa: B008
    genres: str | None = Query(default=None, max_length=500),  # noqa: B008
    genre_mode: str = Query(default="all", alias="genreMode", max_length=10),  # noqa: B008
    status: UserAnime.Status | None = Query(default=None),  # noqa: B008
    favorite: bool | None = Query(default=None),  # noqa: B008
    year_from: int | None = Query(default=None, alias="yearFrom", ge=1900, le=2100),  # noqa: B008
    year_to: int | None = Query(default=None, alias="yearTo", ge=1900, le=2100),  # noqa: B008
    anime_format: Anime.Format | None = Query(default=None, alias="format"),  # noqa: B008
    provider: str | None = Query(default=None, max_length=50),  # noqa: B008
    criterion: str | None = Query(default=None, max_length=50),  # noqa: B008
    tags: str | None = Query(default=None, max_length=200),  # noqa: B008
    tag_mode: str = Query(default="all", alias="tagMode", max_length=10),  # noqa: B008
    spoiler_tags: str = Query(default="include", alias="spoilerTags", max_length=10),  # noqa: B008
    limit: int = Query(default=20, ge=1, le=50),  # noqa: B008
    cursor: str | None = Query(default=None),  # noqa: B008
):
    source = source.strip().lower()
    if source not in ("personal", "external", "criterion"):
        _raise_ranking_error(
            RankingValidationError(
                "Sorgente non supportata: usare personal, external oppure criterion."
            )
        )
    genre_mode = genre_mode.strip().lower()
    provider = provider.strip() if provider else None
    status_value = status.value if status is not None else None
    format_value = anime_format.value if anime_format is not None else None
    criterion_obj: RatingCriterion | None = None
    criterion_key: str | None = None
    if source == "criterion":
        criterion_key = (criterion or "").strip()
        if not criterion_key:
            _raise_ranking_error(
                RankingValidationError(
                    "Con source=criterion specificare il parametro criterion (es. plot)."
                )
            )
        criterion_obj = RatingCriterion.objects.filter(key=criterion_key, active=True).first()
        if criterion_obj is None:
            _raise_ranking_error(
                RankingValidationError(f"Criterio sconosciuto o non attivo: {criterion_key}")
            )
    elif criterion:
        _raise_ranking_error(
            RankingValidationError("Il parametro criterion è valido solo con source=criterion.")
        )
    try:
        genre_slugs = normalize_genre_slugs(genres)
    except RankingValidationError as exc:
        _raise_ranking_error(exc)
    try:
        tag_ids = parse_tag_ids(tags)
        tag_mode_value = parse_tag_mode(tag_mode)
        spoiler_tags_value = parse_spoiler_tags(spoiler_tags)
        validate_owned_tag_ids(request.user, tag_ids)
    except TagFilterError as exc:
        _raise_ranking_error(RankingValidationError(str(exc)))

    fingerprint = filters_fingerprint(
        source=source,
        genres=genre_slugs,
        genre_mode=genre_mode,
        status=status_value,
        favorite=favorite,
        year_from=year_from,
        year_to=year_to,
        anime_format=format_value,
        provider=provider,
        criterion=criterion_key,
        tag_ids=tag_ids,
        tag_mode=tag_mode_value,
        spoiler_tags=spoiler_tags_value,
    )

    after: dict | None = None
    if cursor:
        try:
            payload = decode_cursor(cursor, salt=CURSOR_SALT)
        except InvalidCursorError as exc:
            raise _invalid_cursor() from exc
        if (
            payload.get("v") != 1
            or payload.get("source") != source
            or payload.get("filters") != fingerprint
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
        if source == "personal":
            result = get_personal_ranking(
                request.user,
                genres=genre_slugs,
                genre_mode=genre_mode,
                status=status_value,
                favorite=favorite,
                year_from=year_from,
                year_to=year_to,
                anime_format=format_value,
                tag_ids=tag_ids,
                tag_mode=tag_mode_value,
                spoiler_tags=spoiler_tags_value,
                limit=limit,
                after=after,
            )
        elif source == "criterion":
            assert criterion_obj is not None
            result = get_criterion_ranking(
                request.user,
                criterion_obj,
                genres=genre_slugs,
                genre_mode=genre_mode,
                status=status_value,
                favorite=favorite,
                year_from=year_from,
                year_to=year_to,
                anime_format=format_value,
                tag_ids=tag_ids,
                tag_mode=tag_mode_value,
                spoiler_tags=spoiler_tags_value,
                limit=limit,
                after=after,
            )
        else:
            result = get_external_ranking(
                request.user,
                genres=genre_slugs,
                genre_mode=genre_mode,
                status=status_value,
                favorite=favorite,
                year_from=year_from,
                year_to=year_to,
                anime_format=format_value,
                provider=provider,
                tag_ids=tag_ids,
                tag_mode=tag_mode_value,
                spoiler_tags=spoiler_tags_value,
                limit=limit,
                after=after,
            )
    except RankingValidationError as exc:
        _raise_ranking_error(exc)

    next_cursor = None
    if result.next_payload is not None:
        next_cursor = encode_cursor(
            {
                "v": 1,
                "source": source,
                "filters": fingerprint,
                **result.next_payload,
            },
            salt=CURSOR_SALT,
        )

    return RankingResponse(
        source=source,
        scope=result.scope,
        score_scale=ScoreScale(),
        updated_at=timezone.now(),
        items=[RankingItemOut.model_validate(item) for item in result.items],
        total=result.total,
        next_cursor=next_cursor,
        criterion_key=criterion_obj.key if criterion_obj is not None else None,
        criterion_label=criterion_obj.label if criterion_obj is not None else None,
    )
