"""Logica dei ranking v0.1: personale ed esterno, filtri combinabili, spareggi."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from django.core.exceptions import ObjectDoesNotExist
from django.db.models import BigIntegerField, CharField, Exists, F, OuterRef, Q, Subquery, Value
from django.db.models.functions import Coalesce

from apps.catalog.models import Anime, AnimeTitle, ExternalRating, Genre
from apps.catalog.normalization import normalize_title
from apps.library.models import UserAnime
from apps.library.services import tenths_to_score
from apps.ratings.models import RatingCriterion
from apps.social.community import (
    COMMUNITY_MIN_CONTRIBUTORS,
    community_feature_enabled,
    eligible_community_totals,
    visible_friend_ids,
)
from apps.tags.filters import (
    SPOILER_TAG_MODES,
    TAG_MODES,
    TagFilterError,
    apply_entry_tag_filters,
    validate_owned_tag_ids,
)


class RankingValidationError(ValueError):
    """Parametri di ranking non validi o sorgente non supportata."""


@dataclass
class RankingResult:
    items: list[dict]
    total: int
    scope: str
    next_payload: dict | None


def normalize_genre_slugs(genres: str | tuple[str, ...] | list[str] | None) -> tuple[str, ...]:
    if genres is None:
        return ()
    if isinstance(genres, str):
        raw = genres.split(",")
    else:
        raw = list(genres)
    slugs = tuple(dict.fromkeys(part.strip().lower() for part in raw if part and part.strip()))
    if slugs:
        known = set(Genre.objects.filter(slug__in=slugs).values_list("slug", flat=True))
        unknown = [slug for slug in slugs if slug not in known]
        if unknown:
            raise RankingValidationError("Generi sconosciuti: " + ", ".join(unknown))
    return slugs


def validate_common(
    *,
    genres: tuple[str, ...],
    genre_mode: str,
    year_from: int | None,
    year_to: int | None,
    limit: int,
) -> None:
    if genre_mode not in ("all", "any"):
        raise RankingValidationError("genreMode deve essere 'all' oppure 'any'.")
    if year_from is not None and year_to is not None and year_from > year_to:
        raise RankingValidationError("yearFrom non può essere maggiore di yearTo.")
    if limit < 1 or limit > 50:
        raise RankingValidationError("limit deve essere compreso tra 1 e 50.")


def _validate_tag_args(
    user,
    *,
    tag_ids: tuple[int, ...],
    tag_mode: str,
    spoiler_tags: str,
) -> None:
    if tag_mode not in TAG_MODES:
        raise RankingValidationError("tagMode deve essere 'all' oppure 'any'.")
    if spoiler_tags not in SPOILER_TAG_MODES:
        raise RankingValidationError(
            "spoilerTags deve essere 'include', 'exclude' oppure 'only'."
        )
    try:
        validate_owned_tag_ids(user, tag_ids)
    except TagFilterError as exc:
        raise RankingValidationError(str(exc)) from exc


def filters_fingerprint(
    *,
    source: str,
    genres: tuple[str, ...],
    genre_mode: str,
    status: str | None,
    favorite: bool | None,
    year_from: int | None,
    year_to: int | None,
    anime_format: str | None,
    provider: str | None,
    criterion: str | None = None,
    tag_ids: tuple[int, ...] = (),
    tag_mode: str = "all",
    spoiler_tags: str = "include",
    difference_sign: str = "all",
    min_external_score: float | None = None,
    max_popularity: float | None = None,
    min_vote_count: int | None = None,
) -> str:
    return "|".join(
        [
            f"source={source}",
            f"genres={','.join(genres)}",
            f"genreMode={genre_mode}",
            f"status={status or ''}",
            f"favorite={'' if favorite is None else str(favorite).lower()}",
            f"yearFrom={year_from if year_from is not None else ''}",
            f"yearTo={year_to if year_to is not None else ''}",
            f"format={anime_format or ''}",
            f"provider={provider or ''}",
            f"criterion={criterion or ''}",
            f"tags={','.join(map(str, tag_ids))}",
            f"tagMode={tag_mode}",
            f"spoilerTags={spoiler_tags}",
            f"differenceSign={difference_sign}",
            f"minExternalScore={min_external_score if min_external_score is not None else ''}",
            f"maxPopularity={max_popularity if max_popularity is not None else ''}",
            f"minVoteCount={min_vote_count if min_vote_count is not None else ''}",
        ]
    )


def _normalized_title_annotation(*, outer_ref: str, fallback_field: str):
    display_title = (
        AnimeTitle.objects.filter(
            anime_id=OuterRef(outer_ref),
            kind=AnimeTitle.Kind.DISPLAY,
        )
        .order_by("id")
        .values("normalized_title")[:1]
    )
    return Coalesce(
        Subquery(display_title, output_field=CharField()),
        F(fallback_field),
        output_field=CharField(),
    )


def _apply_common_filters(
    queryset,
    *,
    anime_path: str,
    genres: tuple[str, ...],
    genre_mode: str,
    year_from: int | None,
    year_to: int | None,
    anime_format: str | None,
):
    if genres:
        if genre_mode == "all":
            # Filtri separati sulla relazione M2M: ogni filtro aggiunge un join
            # vincolato a un singolo slug, ottenendo l'intersezione (AND).
            for slug in genres:
                queryset = queryset.filter(**{f"{anime_path}__genres__slug": slug})
        else:
            queryset = queryset.filter(**{f"{anime_path}__genres__slug__in": genres})
            queryset = queryset.distinct()
    if year_from is not None:
        queryset = queryset.filter(**{f"{anime_path}__start_date__year__gte": year_from})
    if year_to is not None:
        queryset = queryset.filter(**{f"{anime_path}__start_date__year__lte": year_to})
    if anime_format is not None:
        queryset = queryset.filter(**{f"{anime_path}__format": anime_format})
    return queryset


def _serialize_base(anime: Anime) -> dict:
    return {
        "anime_id": anime.pk,
        "title": anime.title_display,
        "title_original": anime.title_original,
        "format": anime.format,
        "start_date": anime.start_date,
    }


def _display_title_key(anime: Anime) -> str:
    titles = [title for title in anime.titles.all() if title.kind == AnimeTitle.Kind.DISPLAY]
    if titles:
        first = min(titles, key=lambda row: row.id)
        return first.normalized_title
    return normalize_title(anime.title_display)


def _external_snapshot(anime: Anime, *, provider: str | None):
    refs = sorted(anime.external_refs.all(), key=lambda row: row.id)
    for ref in refs:
        if provider and ref.provider != provider:
            continue
        try:
            rating = ref.rating
        except (ObjectDoesNotExist, AttributeError):
            continue
        if rating.normalized_score is not None:
            return ref, rating
    return None, None


def _ranking_average_score(sum_tenths: int, count: int) -> float:
    average = (Decimal(sum_tenths) / Decimal(count) / Decimal("10")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    return float(average)


def get_friends_ranking(
    user,
    *,
    genres: tuple[str, ...] = (),
    genre_mode: str = "all",
    status: str | None = None,
    favorite: bool | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
    anime_format: str | None = None,
    tag_ids: tuple[int, ...] = (),
    tag_mode: str = "all",
    spoiler_tags: str = "include",
    limit: int = 20,
    after: dict | None = None,
) -> RankingResult:
    """Ranking degli amici: media semplice dei voti visibili dei propri amici."""
    validate_common(
        genres=genres,
        genre_mode=genre_mode,
        year_from=year_from,
        year_to=year_to,
        limit=limit,
    )
    _validate_tag_args(user, tag_ids=tag_ids, tag_mode=tag_mode, spoiler_tags=spoiler_tags)
    if status is not None and status not in UserAnime.Status.values:
        raise RankingValidationError("Stato personale non valido.")
    if anime_format is not None and anime_format not in Anime.Format.values:
        raise RankingValidationError("Formato non valido.")

    friend_ids = visible_friend_ids(user)
    aggregates: dict[int, dict] = {}
    if friend_ids:
        entries_qs = UserAnime.objects.filter(
            user_id__in=friend_ids, score_tenths__isnull=False
        ).select_related("anime")
        entries_qs = _apply_common_filters(
            entries_qs,
            anime_path="anime",
            genres=genres,
            genre_mode=genre_mode,
            year_from=year_from,
            year_to=year_to,
            anime_format=anime_format,
        )
        for entry in entries_qs:
            bucket = aggregates.get(entry.anime_id)
            if bucket is None:
                aggregates[entry.anime_id] = {
                    "anime": entry.anime,
                    "sum_tenths": entry.score_tenths,
                    "count": 1,
                }
            else:
                bucket["sum_tenths"] += entry.score_tenths
                bucket["count"] += 1

    if aggregates and (
        status is not None or favorite is not None or tag_ids or spoiler_tags != "include"
    ):
        requester_qs = UserAnime.objects.filter(user=user, anime_id__in=list(aggregates))
        if status is not None:
            requester_qs = requester_qs.filter(status=status)
        if favorite is not None:
            requester_qs = requester_qs.filter(favorite=favorite)
        requester_qs = apply_entry_tag_filters(
            requester_qs, tag_ids=tag_ids, tag_mode=tag_mode, spoiler_tags=spoiler_tags
        )
        allowed = set(requester_qs.values_list("anime_id", flat=True))
        aggregates = {key: value for key, value in aggregates.items() if key in allowed}

    rows: list[dict] = []
    for anime_id, bucket in aggregates.items():
        from fractions import Fraction

        rows.append(
            {
                **bucket,
                "anime_id": anime_id,
                "title_key": _display_title_key(bucket["anime"]),
                "average": Fraction(bucket["sum_tenths"], bucket["count"]),
            }
        )
    rows.sort(
        key=lambda row: (-row["average"], -row["count"], row["title_key"], row["anime_id"])
    )
    total = len(rows)
    offset = int(after["offset"]) if after else 0
    if after:
        from fractions import Fraction

        cursor_avg = Fraction(int(after["sum_tenths"]), int(after["friends_count"]))
        cursor_count = int(after["friends_count"])
        cursor_title = str(after["title_key"])
        cursor_id = int(after["anime_id"])
        rows = [
            row
            for row in rows
            if (
                row["average"] < cursor_avg
                or (
                    row["average"] == cursor_avg
                    and (
                        row["count"] < cursor_count
                        or (
                            row["count"] == cursor_count
                            and (
                                row["title_key"] > cursor_title
                                or (
                                    row["title_key"] == cursor_title
                                    and row["anime_id"] > cursor_id
                                )
                            )
                        )
                    )
                )
            )
        ]
    page_rows = rows[: limit + 1]
    has_more = len(page_rows) > limit
    page_rows = page_rows[:limit]
    items: list[dict] = []
    for index, row in enumerate(page_rows):
        item = _serialize_base(row["anime"])
        item.update(
            {
                "rank": offset + index + 1,
                "personal_score": None,
                "external_score": None,
                "friends_score": _ranking_average_score(row["sum_tenths"], row["count"]),
                "friends_vote_count": row["count"],
            }
        )
        items.append(item)
    next_payload = None
    if has_more and page_rows:
        last = page_rows[-1]
        next_payload = {
            "sum_tenths": last["sum_tenths"],
            "friends_count": last["count"],
            "title_key": last["title_key"],
            "anime_id": last["anime_id"],
            "offset": offset + len(page_rows),
        }
    return RankingResult(
        items=items,
        total=total,
        scope="friends-ratings:visible-friends",
        next_payload=next_payload,
    )


def get_community_ranking(
    user,
    *,
    genres: tuple[str, ...] = (),
    genre_mode: str = "all",
    status: str | None = None,
    favorite: bool | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
    anime_format: str | None = None,
    tag_ids: tuple[int, ...] = (),
    tag_mode: str = "all",
    spoiler_tags: str = "include",
    limit: int = 20,
    after: dict | None = None,
) -> RankingResult:
    """Ranking community interna: media semplice sui soli voti con consenso, soglia 5."""
    from fractions import Fraction

    validate_common(
        genres=genres,
        genre_mode=genre_mode,
        year_from=year_from,
        year_to=year_to,
        limit=limit,
    )
    _validate_tag_args(user, tag_ids=tag_ids, tag_mode=tag_mode, spoiler_tags=spoiler_tags)
    if status is not None and status not in UserAnime.Status.values:
        raise RankingValidationError("Stato personale non valido.")
    if anime_format is not None and anime_format not in Anime.Format.values:
        raise RankingValidationError("Formato non valido.")
    if not community_feature_enabled():
        raise RankingValidationError("Community interna non attiva.")

    totals = {
        anime_id: data
        for anime_id, data in eligible_community_totals().items()
        if data["contributor_count"] >= COMMUNITY_MIN_CONTRIBUTORS
    }
    aggregate_rows: list[dict] = []
    if totals:
        anime_qs = Anime.objects.filter(pk__in=list(totals)).prefetch_related("titles")
        if genres:
            if genre_mode == "all":
                for slug in genres:
                    anime_qs = anime_qs.filter(genres__slug=slug)
            else:
                anime_qs = anime_qs.filter(genres__slug__in=genres).distinct()
        if year_from is not None:
            anime_qs = anime_qs.filter(start_date__year__gte=year_from)
        if year_to is not None:
            anime_qs = anime_qs.filter(start_date__year__lte=year_to)
        if anime_format is not None:
            anime_qs = anime_qs.filter(format=anime_format)
        allowed_filters_active = bool(
            status is not None
            or favorite is not None
            or tag_ids
            or spoiler_tags != "include"
        )
        allowed_ids: set[int] | None = None
        if allowed_filters_active:
            requester_qs = UserAnime.objects.filter(user=user, anime_id__in=list(totals))
            if status is not None:
                requester_qs = requester_qs.filter(status=status)
            if favorite is not None:
                requester_qs = requester_qs.filter(favorite=favorite)
            requester_qs = apply_entry_tag_filters(
                requester_qs, tag_ids=tag_ids, tag_mode=tag_mode, spoiler_tags=spoiler_tags
            )
            allowed_ids = set(requester_qs.values_list("anime_id", flat=True))
        for anime in anime_qs:
            if allowed_ids is not None and anime.pk not in allowed_ids:
                continue
            data = totals[anime.pk]
            aggregate_rows.append(
                {
                    "anime": anime,
                    "anime_id": anime.pk,
                    "sum_tenths": data["sum_tenths"],
                    "count": data["contributor_count"],
                    "title_key": _display_title_key(anime),
                    "average": Fraction(data["sum_tenths"], data["contributor_count"]),
                }
            )
    aggregate_rows.sort(
        key=lambda row: (-row["average"], -row["count"], row["title_key"], row["anime_id"])
    )
    total = len(aggregate_rows)
    offset = int(after["offset"]) if after else 0
    if after:
        cursor_avg = Fraction(int(after["sum_tenths"]), int(after["contributor_count"]))
        cursor_count = int(after["contributor_count"])
        cursor_title = str(after["title_key"])
        cursor_id = int(after["anime_id"])
        aggregate_rows = [
            row
            for row in aggregate_rows
            if (
                row["average"] < cursor_avg
                or (
                    row["average"] == cursor_avg
                    and (
                        row["count"] < cursor_count
                        or (
                            row["count"] == cursor_count
                            and (
                                row["title_key"] > cursor_title
                                or (
                                    row["title_key"] == cursor_title
                                    and row["anime_id"] > cursor_id
                                )
                            )
                        )
                    )
                )
            )
        ]
    page_rows = aggregate_rows[: limit + 1]
    has_more = len(page_rows) > limit
    page_rows = page_rows[:limit]
    items: list[dict] = []
    for index, row in enumerate(page_rows):
        item = _serialize_base(row["anime"])
        item.update(
            {
                "rank": offset + index + 1,
                "personal_score": None,
                "external_score": None,
                "community_score": _ranking_average_score(row["sum_tenths"], row["count"]),
                "community_vote_count": row["count"],
            }
        )
        items.append(item)
    next_payload = None
    if has_more and page_rows:
        last = page_rows[-1]
        next_payload = {
            "sum_tenths": last["sum_tenths"],
            "contributor_count": last["count"],
            "title_key": last["title_key"],
            "anime_id": last["anime_id"],
            "offset": offset + len(page_rows),
        }
    return RankingResult(
        items=items,
        total=total,
        scope=(
            "community-internal:consented-votes:"
            f"minContributors={COMMUNITY_MIN_CONTRIBUTORS}"
        ),
        next_payload=next_payload,
    )


def get_difference_ranking(
    user,
    *,
    genres: tuple[str, ...] = (),
    genre_mode: str = "all",
    status: str | None = None,
    favorite: bool | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
    anime_format: str | None = None,
    provider: str | None = None,
    difference_sign: str = "all",
    tag_ids: tuple[int, ...] = (),
    tag_mode: str = "all",
    spoiler_tags: str = "include",
    limit: int = 20,
    after: dict | None = None,
) -> RankingResult:
    """Ranking per differenza voto personale − voto esterno (v0.3).

    Universo: titoli della propria libreria con voto personale e uno snapshot
    esterno disponibile (per il provider scelto, se indicato). I titoli senza
    una delle due valutazioni sono esclusi, mai trattati come 0.
    """
    validate_common(
        genres=genres,
        genre_mode=genre_mode,
        year_from=year_from,
        year_to=year_to,
        limit=limit,
    )
    _validate_tag_args(user, tag_ids=tag_ids, tag_mode=tag_mode, spoiler_tags=spoiler_tags)
    sign_aliases = {"positive": "above", "negative": "below"}
    difference_sign = sign_aliases.get(difference_sign, difference_sign)
    if difference_sign not in ("all", "above", "below", "equal"):
        raise RankingValidationError(
            "differenceSign deve essere all, above, below oppure equal."
        )
    if status is not None and status not in UserAnime.Status.values:
        raise RankingValidationError("Stato personale non valido.")
    if anime_format is not None and anime_format not in Anime.Format.values:
        raise RankingValidationError("Formato non valido.")

    base = (
        UserAnime.objects.filter(user=user, score_tenths__isnull=False)
        .select_related("anime")
        .prefetch_related("anime__titles", "anime__external_refs__rating")
    )
    base = _apply_common_filters(
        base,
        anime_path="anime",
        genres=genres,
        genre_mode=genre_mode,
        year_from=year_from,
        year_to=year_to,
        anime_format=anime_format,
    )
    if status is not None:
        base = base.filter(status=status)
    if favorite is not None:
        base = base.filter(favorite=favorite)
    base = apply_entry_tag_filters(
        base, tag_ids=tag_ids, tag_mode=tag_mode, spoiler_tags=spoiler_tags
    )

    candidates: list[dict] = []
    for entry in base:
        ref, rating = _external_snapshot(entry.anime, provider=provider)
        if ref is None or rating is None:
            continue
        personal = Decimal(entry.score_tenths) / Decimal("10")
        external = Decimal(rating.normalized_score)
        difference = (personal - external).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        if difference_sign == "above" and difference <= 0:
            continue
        if difference_sign == "below" and difference >= 0:
            continue
        if difference_sign == "equal" and difference != 0:
            continue
        candidates.append(
            {
                "entry": entry,
                "ref": ref,
                "rating": rating,
                "personal": personal,
                "external": external,
                "difference": difference,
                "title_key": _display_title_key(entry.anime),
            }
        )
    candidates.sort(
        key=lambda row: (-row["difference"], row["title_key"], row["entry"].anime_id)
    )
    total = len(candidates)
    offset = int(after["offset"]) if after else 0
    if after:
        cursor_difference = Decimal(str(after["difference"]))
        cursor_title = str(after["title_key"])
        cursor_id = int(after["anime_id"])
        candidates = [
            row
            for row in candidates
            if (
                row["difference"] < cursor_difference
                or (
                    row["difference"] == cursor_difference
                    and (
                        row["title_key"] > cursor_title
                        or (
                            row["title_key"] == cursor_title
                            and row["entry"].anime_id > cursor_id
                        )
                    )
                )
            )
        ]
    rows = candidates[: limit + 1]
    has_more = len(rows) > limit
    rows = rows[:limit]
    items: list[dict] = []
    for index, row in enumerate(rows):
        entry = row["entry"]
        item = _serialize_base(entry.anime)
        item.update(
            {
                "rank": offset + index + 1,
                "personal_score": float(row["personal"]),
                "external_score": float(row["external"]),
                "external_provider": row["ref"].provider,
                "external_vote_count": row["rating"].vote_count,
                "external_popularity": (
                    float(row["rating"].popularity)
                    if row["rating"].popularity is not None
                    else None
                ),
                "difference": float(row["difference"]),
            }
        )
        items.append(item)
    next_payload = None
    if has_more and rows:
        last = rows[-1]
        next_payload = {
            "difference": str(last["difference"]),
            "title_key": last["title_key"],
            "anime_id": last["entry"].anime_id,
            "offset": offset + len(rows),
        }
    return RankingResult(
        items=items,
        total=total,
        scope=(
            f"community-difference:provider={provider}"
            if provider
            else "community-difference:local-catalog"
        ),
        next_payload=next_payload,
    )


def get_hidden_gems_ranking(
    user,
    *,
    genres: tuple[str, ...] = (),
    genre_mode: str = "all",
    status: str | None = None,
    favorite: bool | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
    anime_format: str | None = None,
    provider: str | None = None,
    min_external_score: Decimal = Decimal("8.0"),
    max_popularity: Decimal = Decimal("5000"),
    min_vote_count: int = 100,
    tag_ids: tuple[int, ...] = (),
    tag_mode: str = "all",
    spoiler_tags: str = "include",
    limit: int = 20,
    after: dict | None = None,
) -> RankingResult:
    """Hidden gems: voto esterno alto, popolarità bassa e basi statistiche minime."""
    validate_common(
        genres=genres,
        genre_mode=genre_mode,
        year_from=year_from,
        year_to=year_to,
        limit=limit,
    )
    _validate_tag_args(user, tag_ids=tag_ids, tag_mode=tag_mode, spoiler_tags=spoiler_tags)
    if status is not None and status not in UserAnime.Status.values:
        raise RankingValidationError("Stato personale non valido.")
    if anime_format is not None and anime_format not in Anime.Format.values:
        raise RankingValidationError("Formato non valido.")

    base = (
        ExternalRating.objects.filter(
            normalized_score__isnull=False,
            normalized_score__gte=min_external_score,
            vote_count__isnull=False,
            vote_count__gte=min_vote_count,
            popularity__isnull=False,
            popularity__lte=max_popularity,
        )
        .annotate(
            title_key=_normalized_title_annotation(
                outer_ref="ref__anime_id", fallback_field="ref__anime__title_display"
            ),
            vote_key=Coalesce("vote_count", Value(-1), output_field=BigIntegerField()),
        )
        .select_related("ref", "ref__anime")
    )
    if provider:
        base = base.filter(ref__provider=provider)
    base = _apply_common_filters(
        base,
        anime_path="ref__anime",
        genres=genres,
        genre_mode=genre_mode,
        year_from=year_from,
        year_to=year_to,
        anime_format=anime_format,
    )
    if status is not None or favorite is not None or tag_ids or spoiler_tags != "include":
        entry_qs = UserAnime.objects.filter(user=user, anime_id=OuterRef("ref__anime_id"))
        if status is not None:
            entry_qs = entry_qs.filter(status=status)
        if favorite is not None:
            entry_qs = entry_qs.filter(favorite=favorite)
        if tag_ids:
            if tag_mode == "all":
                for tag_id in tag_ids:
                    entry_qs = entry_qs.filter(tags__personal_tag_id=tag_id)
            else:
                entry_qs = entry_qs.filter(tags__personal_tag_id__in=tag_ids)
        if spoiler_tags == "exclude":
            entry_qs = entry_qs.exclude(tags__personal_tag__spoiler=True)
        elif spoiler_tags == "only":
            entry_qs = entry_qs.filter(tags__personal_tag__spoiler=True)
        base = base.filter(Exists(entry_qs))

    total = base.count()
    queryset = base.order_by("-normalized_score", "-vote_key", "title_key", "ref__anime_id")
    offset = 0
    if after:
        offset = int(after["offset"])
        score = Decimal(str(after["normalized_score"]))
        vote_key = int(after["vote_key"])
        title_key = str(after["title_key"])
        anime_id = int(after["anime_id"])
        queryset = queryset.filter(
            Q(normalized_score__lt=score)
            | Q(normalized_score=score, vote_key__lt=vote_key)
            | Q(normalized_score=score, vote_key=vote_key, title_key__gt=title_key)
            | Q(
                normalized_score=score,
                vote_key=vote_key,
                title_key=title_key,
                ref__anime_id__gt=anime_id,
            )
        )
    rows = list(queryset[: limit + 1])
    has_more = len(rows) > limit
    rows = rows[:limit]
    items: list[dict] = []
    for index, rating_row in enumerate(rows):
        anime = rating_row.ref.anime
        item = _serialize_base(anime)
        item.update(
            {
                "rank": offset + index + 1,
                "personal_score": None,
                "external_score": float(rating_row.normalized_score),
                "external_provider": rating_row.ref.provider,
                "external_vote_count": rating_row.vote_count,
                "external_popularity": (
                    float(rating_row.popularity)
                    if rating_row.popularity is not None
                    else None
                ),
            }
        )
        items.append(item)
    next_payload = None
    if has_more and rows:
        last = rows[-1]
        next_payload = {
            "normalized_score": str(last.normalized_score),
            "vote_key": last.vote_key,
            "title_key": last.title_key or "",
            "anime_id": last.ref.anime_id,
            "offset": offset + len(rows),
        }
    scope = (
        f"hidden-gems:provider={provider}"
        if provider
        else "hidden-gems:local-catalog"
    )
    scope += (
        f":minScore={min_external_score},maxPopularity={max_popularity},"
        f"minVotes={min_vote_count}"
    )
    return RankingResult(
        items=items,
        total=total,
        scope=scope,
        next_payload=next_payload,
    )


def get_personal_ranking(
    user,
    *,
    genres: tuple[str, ...] = (),
    genre_mode: str = "all",
    status: str | None = None,
    favorite: bool | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
    anime_format: str | None = None,
    tag_ids: tuple[int, ...] = (),
    tag_mode: str = "all",
    spoiler_tags: str = "include",
    limit: int = 20,
    after: dict | None = None,
) -> RankingResult:
    validate_common(
        genres=genres,
        genre_mode=genre_mode,
        year_from=year_from,
        year_to=year_to,
        limit=limit,
    )
    _validate_tag_args(user, tag_ids=tag_ids, tag_mode=tag_mode, spoiler_tags=spoiler_tags)
    if status is not None and status not in UserAnime.Status.values:
        raise RankingValidationError("Stato personale non valido.")
    if anime_format is not None and anime_format not in Anime.Format.values:
        raise RankingValidationError("Formato non valido.")

    base = (
        UserAnime.objects.filter(user=user, score_tenths__isnull=False)
        .annotate(
            title_key=_normalized_title_annotation(
                outer_ref="anime_id", fallback_field="anime__title_display"
            )
        )
        .select_related("anime")
    )
    base = _apply_common_filters(
        base,
        anime_path="anime",
        genres=genres,
        genre_mode=genre_mode,
        year_from=year_from,
        year_to=year_to,
        anime_format=anime_format,
    )
    if status is not None:
        base = base.filter(status=status)
    if favorite is not None:
        base = base.filter(favorite=favorite)
    base = apply_entry_tag_filters(
        base, tag_ids=tag_ids, tag_mode=tag_mode, spoiler_tags=spoiler_tags
    )

    total = base.count()
    queryset = base.order_by("-score_tenths", "title_key", "anime_id")
    offset = 0
    if after:
        offset = int(after["offset"])
        score = int(after["score_tenths"])
        title_key = str(after["title_key"])
        anime_id = int(after["anime_id"])
        queryset = queryset.filter(
            Q(score_tenths__lt=score)
            | Q(score_tenths=score, title_key__gt=title_key)
            | Q(score_tenths=score, title_key=title_key, anime_id__gt=anime_id)
        )

    rows = list(queryset[: limit + 1])
    has_more = len(rows) > limit
    rows = rows[:limit]

    items: list[dict] = []
    for index, entry in enumerate(rows):
        item = _serialize_base(entry.anime)
        item.update(
            {
                "rank": offset + index + 1,
                "personal_score": float(tenths_to_score(entry.score_tenths)),
                "external_score": None,
                "external_provider": None,
                "external_vote_count": None,
            }
        )
        items.append(item)

    next_payload = None
    if has_more and rows:
        last = rows[-1]
        next_payload = {
            "score_tenths": last.score_tenths,
            "title_key": last.title_key or "",
            "anime_id": last.anime_id,
            "offset": offset + len(rows),
        }
    return RankingResult(
        items=items,
        total=total,
        scope="my-rated-anime",
        next_payload=next_payload,
    )


def get_criterion_ranking(
    user,
    criterion: RatingCriterion,
    *,
    genres: tuple[str, ...] = (),
    genre_mode: str = "all",
    status: str | None = None,
    favorite: bool | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
    anime_format: str | None = None,
    tag_ids: tuple[int, ...] = (),
    tag_mode: str = "all",
    spoiler_tags: str = "include",
    limit: int = 20,
    after: dict | None = None,
) -> RankingResult:
    """Ranking personale per criterio secondario (v0.2).

    Universo: anime dell'utente con quel criterio compilato, ordinati per voto
    secondario decrescente, poi titolo normalizzato e ID (stessi tie-break del
    ranking personale).
    """
    validate_common(
        genres=genres,
        genre_mode=genre_mode,
        year_from=year_from,
        year_to=year_to,
        limit=limit,
    )
    _validate_tag_args(user, tag_ids=tag_ids, tag_mode=tag_mode, spoiler_tags=spoiler_tags)
    if status is not None and status not in UserAnime.Status.values:
        raise RankingValidationError("Stato personale non valido.")
    if anime_format is not None and anime_format not in Anime.Format.values:
        raise RankingValidationError("Formato non valido.")

    base = (
        UserAnime.objects.filter(user=user, secondary_ratings__criterion=criterion)
        .annotate(
            title_key=_normalized_title_annotation(
                outer_ref="anime_id", fallback_field="anime__title_display"
            ),
            criterion_score=F("secondary_ratings__score_tenths"),
        )
        .select_related("anime")
    )
    base = _apply_common_filters(
        base,
        anime_path="anime",
        genres=genres,
        genre_mode=genre_mode,
        year_from=year_from,
        year_to=year_to,
        anime_format=anime_format,
    )
    if status is not None:
        base = base.filter(status=status)
    if favorite is not None:
        base = base.filter(favorite=favorite)
    base = apply_entry_tag_filters(
        base, tag_ids=tag_ids, tag_mode=tag_mode, spoiler_tags=spoiler_tags
    )

    total = base.count()
    queryset = base.order_by("-criterion_score", "title_key", "anime_id")
    offset = 0
    if after:
        offset = int(after["offset"])
        score = int(after["score_tenths"])
        title_key = str(after["title_key"])
        anime_id = int(after["anime_id"])
        queryset = queryset.filter(
            Q(criterion_score__lt=score)
            | Q(criterion_score=score, title_key__gt=title_key)
            | Q(criterion_score=score, title_key=title_key, anime_id__gt=anime_id)
        )

    rows = list(queryset[: limit + 1])
    has_more = len(rows) > limit
    rows = rows[:limit]

    items: list[dict] = []
    for index, entry in enumerate(rows):
        item = _serialize_base(entry.anime)
        personal_score = (
            float(tenths_to_score(entry.score_tenths))
            if entry.score_tenths is not None
            else None
        )
        item.update(
            {
                "rank": offset + index + 1,
                "personal_score": personal_score,
                "external_score": None,
                "external_provider": None,
                "external_vote_count": None,
                "criterion_key": criterion.key,
                "criterion_score": float(tenths_to_score(entry.criterion_score)),
            }
        )
        items.append(item)

    next_payload = None
    if has_more and rows:
        last = rows[-1]
        next_payload = {
            "score_tenths": last.criterion_score,
            "title_key": last.title_key or "",
            "anime_id": last.anime_id,
            "offset": offset + len(rows),
        }
    return RankingResult(
        items=items,
        total=total,
        scope=f"my-criterion:{criterion.key}",
        next_payload=next_payload,
    )


def get_external_ranking(
    user,
    *,
    genres: tuple[str, ...] = (),
    genre_mode: str = "all",
    status: str | None = None,
    favorite: bool | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
    anime_format: str | None = None,
    provider: str | None = None,
    tag_ids: tuple[int, ...] = (),
    tag_mode: str = "all",
    spoiler_tags: str = "include",
    limit: int = 20,
    after: dict | None = None,
) -> RankingResult:
    validate_common(
        genres=genres,
        genre_mode=genre_mode,
        year_from=year_from,
        year_to=year_to,
        limit=limit,
    )
    _validate_tag_args(user, tag_ids=tag_ids, tag_mode=tag_mode, spoiler_tags=spoiler_tags)
    if status is not None and status not in UserAnime.Status.values:
        raise RankingValidationError("Stato personale non valido.")
    if anime_format is not None and anime_format not in Anime.Format.values:
        raise RankingValidationError("Formato non valido.")

    base = (
        ExternalRating.objects.filter(normalized_score__isnull=False)
        .annotate(
            title_key=_normalized_title_annotation(
                outer_ref="ref__anime_id", fallback_field="ref__anime__title_display"
            ),
            vote_key=Coalesce("vote_count", Value(-1), output_field=BigIntegerField()),
        )
        .select_related("ref", "ref__anime")
    )
    if provider:
        base = base.filter(ref__provider=provider)
    base = _apply_common_filters(
        base,
        anime_path="ref__anime",
        genres=genres,
        genre_mode=genre_mode,
        year_from=year_from,
        year_to=year_to,
        anime_format=anime_format,
    )
    if (
        status is not None
        or favorite is not None
        or tag_ids
        or spoiler_tags != "include"
    ):
        entry_qs = UserAnime.objects.filter(user=user, anime_id=OuterRef("ref__anime_id"))
        if status is not None:
            entry_qs = entry_qs.filter(status=status)
        if favorite is not None:
            entry_qs = entry_qs.filter(favorite=favorite)
        if tag_ids:
            if tag_mode == "all":
                for tag_id in tag_ids:
                    entry_qs = entry_qs.filter(tags__personal_tag_id=tag_id)
            else:
                entry_qs = entry_qs.filter(tags__personal_tag_id__in=tag_ids)
        if spoiler_tags == "exclude":
            entry_qs = entry_qs.exclude(tags__personal_tag__spoiler=True)
        elif spoiler_tags == "only":
            entry_qs = entry_qs.filter(tags__personal_tag__spoiler=True)
        base = base.filter(Exists(entry_qs))

    total = base.count()
    queryset = base.order_by("-normalized_score", "-vote_key", "title_key", "ref__anime_id")
    offset = 0
    if after:
        offset = int(after["offset"])
        score = Decimal(str(after["normalized_score"]))
        vote_key = int(after["vote_key"])
        title_key = str(after["title_key"])
        anime_id = int(after["anime_id"])
        queryset = queryset.filter(
            Q(normalized_score__lt=score)
            | Q(normalized_score=score, vote_key__lt=vote_key)
            | Q(normalized_score=score, vote_key=vote_key, title_key__gt=title_key)
            | Q(
                normalized_score=score,
                vote_key=vote_key,
                title_key=title_key,
                ref__anime_id__gt=anime_id,
            )
        )

    rows = list(queryset[: limit + 1])
    has_more = len(rows) > limit
    rows = rows[:limit]

    items: list[dict] = []
    for index, rating_row in enumerate(rows):
        anime = rating_row.ref.anime
        item = _serialize_base(anime)
        item.update(
            {
                "rank": offset + index + 1,
                "personal_score": None,
                "external_score": float(rating_row.normalized_score),
                "external_provider": rating_row.ref.provider,
                "external_vote_count": rating_row.vote_count,
            }
        )
        items.append(item)

    next_payload = None
    if has_more and rows:
        last = rows[-1]
        next_payload = {
            "normalized_score": str(last.normalized_score),
            "vote_key": last.vote_key,
            "title_key": last.title_key or "",
            "anime_id": last.ref.anime_id,
            "offset": offset + len(rows),
        }
    scope = (
        f"external-snapshots:provider={provider}"
        if provider
        else "external-snapshots:local-catalog"
    )
    return RankingResult(
        items=items,
        total=total,
        scope=scope,
        next_payload=next_payload,
    )
