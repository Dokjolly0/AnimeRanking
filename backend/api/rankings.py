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
    get_community_ranking,
    get_criterion_ranking,
    get_difference_ranking,
    get_external_ranking,
    get_friends_ranking,
    get_hidden_gems_ranking,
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
    difference: float | None = None
    external_popularity: float | None = None
    friends_score: float | None = None
    friends_vote_count: int | None = None
    community_score: float | None = None
    community_vote_count: int | None = None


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
    difference_sign: str = Query(default="all", alias="differenceSign", max_length=10),  # noqa: B008
    min_external_score: float | None = Query(  # noqa: B008
        default=None, alias="minExternalScore", ge=0, le=10
    ),
    max_popularity: float | None = Query(  # noqa: B008
        default=None, alias="maxPopularity", ge=0, le=1_000_000_000
    ),
    min_vote_count: int | None = Query(  # noqa: B008
        default=None, alias="minVoteCount", ge=0
    ),
    tags: str | None = Query(default=None, max_length=200),  # noqa: B008
    tag_mode: str = Query(default="all", alias="tagMode", max_length=10),  # noqa: B008
    spoiler_tags: str = Query(default="include", alias="spoilerTags", max_length=10),  # noqa: B008
    limit: int = Query(default=20, ge=1, le=50),  # noqa: B008
    cursor: str | None = Query(default=None),  # noqa: B008
):
    source = source.strip().lower()
    if source not in (
        "personal",
        "external",
        "criterion",
        "difference",
        "hidden-gems",
        "friends",
        "community",
    ):
        _raise_ranking_error(
            RankingValidationError(
                "Sorgente non supportata: usare personal, external, criterion, "
                "difference, hidden-gems, friends oppure community."
            )
        )
    genre_mode = genre_mode.strip().lower()
    provider = provider.strip() if provider else None
    status_value = status.value if status is not None else None
    format_value = anime_format.value if anime_format is not None else None
    difference_sign = difference_sign.strip().lower()
    difference_sign = {"positive": "above", "negative": "below"}.get(
        difference_sign, difference_sign
    )
    if difference_sign not in ("all", "above", "below", "equal"):
        _raise_ranking_error(
            RankingValidationError(
                "differenceSign deve essere all, above, below oppure equal."
            )
        )
    if source != "difference" and difference_sign != "all":
        _raise_ranking_error(
            RankingValidationError(
                "Il parametro differenceSign è valido solo con source=difference."
            )
        )
    hidden_defaults = {"minExternalScore": 8.0, "maxPopularity": 5000.0, "minVoteCount": 100}
    if source == "hidden-gems":
        min_external_value = (
            min_external_score
            if min_external_score is not None
            else hidden_defaults["minExternalScore"]
        )
        max_popularity_value = (
            max_popularity if max_popularity is not None else hidden_defaults["maxPopularity"]
        )
        min_vote_count_value = (
            min_vote_count if min_vote_count is not None else hidden_defaults["minVoteCount"]
        )
        if max_popularity_value <= 0:
            _raise_ranking_error(
                RankingValidationError("maxPopularity deve essere maggiore di zero.")
            )
    else:
        if (
            min_external_score is not None
            or max_popularity is not None
            or min_vote_count is not None
        ):
            _raise_ranking_error(
                RankingValidationError(
                    "minExternalScore, maxPopularity e minVoteCount sono validi solo "
                    "con source=hidden-gems."
                )
            )
        min_external_value = max_popularity_value = min_vote_count_value = None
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
        difference_sign=difference_sign,
        min_external_score=min_external_value,
        max_popularity=max_popularity_value,
        min_vote_count=min_vote_count_value,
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
        elif source == "difference":
            result = get_difference_ranking(
                request.user,
                genres=genre_slugs,
                genre_mode=genre_mode,
                status=status_value,
                favorite=favorite,
                year_from=year_from,
                year_to=year_to,
                anime_format=format_value,
                provider=provider,
                difference_sign=difference_sign,
                tag_ids=tag_ids,
                tag_mode=tag_mode_value,
                spoiler_tags=spoiler_tags_value,
                limit=limit,
                after=after,
            )
        elif source == "friends":
            result = get_friends_ranking(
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
        elif source == "community":
            result = get_community_ranking(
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
        elif source == "hidden-gems":
            assert min_external_value is not None
            assert max_popularity_value is not None
            assert min_vote_count_value is not None
            result = get_hidden_gems_ranking(
                request.user,
                genres=genre_slugs,
                genre_mode=genre_mode,
                status=status_value,
                favorite=favorite,
                year_from=year_from,
                year_to=year_to,
                anime_format=format_value,
                provider=provider,
                min_external_score=Decimal(str(min_external_value)),
                max_popularity=Decimal(str(max_popularity_value)),
                min_vote_count=int(min_vote_count_value),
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

    score_scale = ScoreScale(min=-10, max=10) if source == "difference" else ScoreScale()
    return RankingResponse(
        source=source,
        scope=result.scope,
        score_scale=score_scale,
        updated_at=timezone.now(),
        items=[RankingItemOut.model_validate(item) for item in result.items],
        total=result.total,
        next_cursor=next_cursor,
        criterion_key=criterion_obj.key if criterion_obj is not None else None,
        criterion_label=criterion_obj.label if criterion_obj is not None else None,
    )
