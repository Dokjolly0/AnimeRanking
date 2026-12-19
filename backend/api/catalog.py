from __future__ import annotations

from datetime import date, datetime
from urllib.parse import urlparse

from django.core.exceptions import ObjectDoesNotExist
from django.db.models import Prefetch
from ninja import Field, Query, Router, Status
from ninja.errors import HttpError
from ninja.security import SessionAuth
from pydantic import field_validator, model_validator

from api.cursor import InvalidCursorError, decode_cursor, encode_cursor
from api.schemas import APISchema
from apps.catalog.models import Anime, Genre
from apps.catalog.normalization import normalize_title
from apps.catalog.services import (
    CatalogPermissionError,
    CatalogValidationError,
    create_manual_anime,
)

router = Router(tags=["catalog"], by_alias=True)
session_auth = SessionAuth()
SEARCH_CURSOR_SALT = "catalog.search"


class GenreOut(APISchema):
    slug: str
    display_name: str


class TitleOut(APISchema):
    kind: str
    title: str
    locale: str = ""


class AnimeCreateRequest(APISchema):
    title_display: str = Field(min_length=1, max_length=255)
    title_original: str = Field(default="", max_length=255)
    alternative_titles: list[str] = Field(default_factory=list, max_length=20)
    synopsis: str = Field(default="", max_length=10_000)
    cover_url: str | None = Field(default=None, max_length=500)
    format: Anime.Format = Anime.Format.UNKNOWN
    release_status: Anime.ReleaseStatus = Anime.ReleaseStatus.UNKNOWN
    start_date: date | None = None
    end_date: date | None = None
    episode_count: int | None = Field(default=None, ge=1, le=100_000)
    duration_minutes: int | None = Field(default=None, ge=1, le=10_000)
    adult_content: bool = False
    genre_slugs: list[str] = Field(default_factory=list, max_length=30)

    @field_validator("title_display")
    @classmethod
    def title_not_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Il titolo non può essere vuoto.")
        return cleaned

    @field_validator("alternative_titles")
    @classmethod
    def clean_alternatives(cls, values: list[str]) -> list[str]:
        cleaned = [value.strip() for value in values if value and value.strip()]
        if any(len(value) > 255 for value in cleaned):
            raise ValueError("Titolo alternativo troppo lungo (massimo 255 caratteri).")
        return cleaned

    @field_validator("cover_url")
    @classmethod
    def cover_url_safe(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        parsed = urlparse(cleaned)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError("coverUrl deve essere un URL http/https valido.")
        return cleaned

    @model_validator(mode="after")
    def dates_consistent(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("La data di fine non può precedere la data di inizio.")
        return self


class AnimeSummary(APISchema):
    id: int
    origin: str
    title_display: str
    title_original: str
    format: str
    release_status: str
    start_date: date | None
    episode_count: int | None
    cover_url: str | None
    genres: list[GenreOut]


class ExternalRatingOut(APISchema):
    provider: str
    score: float
    vote_count: int | None = None
    popularity: float | None = None
    source_url: str | None = None
    fetched_at: datetime
    expires_at: datetime | None = None


class AnimeDetail(AnimeSummary):
    synopsis: str
    end_date: date | None
    duration_minutes: int | None
    adult_content: bool
    titles: list[TitleOut]
    external_rating: ExternalRatingOut | None = None


class SearchResponse(APISchema):
    items: list[AnimeSummary]
    total: int
    next_cursor: str | None = None


def _prefetched_anime():
    return Anime.objects.prefetch_related(
        Prefetch("genres", queryset=Genre.objects.order_by("display_name")),
        "titles",
        "external_refs__rating",
    )


def _genre_list(anime: Anime) -> list[GenreOut]:
    return [
        GenreOut(slug=genre.slug, display_name=genre.display_name) for genre in anime.genres.all()
    ]


def anime_summary(anime: Anime) -> AnimeSummary:
    return AnimeSummary(
        id=anime.pk,
        origin=anime.origin,
        title_display=anime.title_display,
        title_original=anime.title_original,
        format=anime.format,
        release_status=anime.release_status,
        start_date=anime.start_date,
        episode_count=anime.episode_count,
        cover_url=anime.cover_url or None,
        genres=_genre_list(anime),
    )


def _external_rating(anime: Anime) -> ExternalRatingOut | None:
    for ref in anime.external_refs.all():
        try:
            rating = ref.rating
        except (ObjectDoesNotExist, AttributeError):  # reverse OneToOne assente
            continue
        if rating.normalized_score is None:
            continue
        return ExternalRatingOut(
            provider=ref.provider,
            score=float(rating.normalized_score),
            vote_count=rating.vote_count,
            popularity=float(rating.popularity) if rating.popularity is not None else None,
            source_url=ref.source_url or None,
            fetched_at=rating.fetched_at,
            expires_at=rating.expires_at,
        )
    return None


def _detail(anime: Anime) -> AnimeDetail:
    return AnimeDetail(
        **anime_summary(anime).model_dump(by_alias=False),
        synopsis=anime.synopsis,
        end_date=anime.end_date,
        duration_minutes=anime.duration_minutes,
        adult_content=anime.adult_content,
        titles=[
            TitleOut(kind=title.kind, title=title.title, locale=title.locale)
            for title in anime.titles.all()
        ],
        external_rating=_external_rating(anime),
    )


def _invalid_cursor() -> HttpError:
    return HttpError(400, {"code": "INVALID_CURSOR", "message": "Cursore non valido."})


@router.get("/search", response=SearchResponse, auth=session_auth)
def search_anime(
    request,
    q: str = Query(default="", max_length=200),
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = Query(default=None),
):
    normalized_query = normalize_title(q)
    if len(normalized_query) < 2:
        return SearchResponse(items=[], total=0, next_cursor=None)

    matches = Anime.objects.filter(titles__normalized_title__contains=normalized_query).distinct()
    total = matches.count()

    if cursor:
        try:
            payload = decode_cursor(cursor, salt=SEARCH_CURSOR_SALT)
        except InvalidCursorError as exc:
            raise _invalid_cursor() from exc
        if (
            payload.get("v") != 1
            or payload.get("sort") != "id"
            or payload.get("q") != normalized_query
            or not isinstance(payload.get("after"), int)
        ):
            raise _invalid_cursor()
        matches = matches.filter(pk__gt=payload["after"])

    page = list(
        matches.order_by("id").prefetch_related(
            Prefetch("genres", queryset=Genre.objects.order_by("display_name"))
        )[: limit + 1]
    )
    has_more = len(page) > limit
    page = page[:limit]
    next_cursor = None
    if has_more and page:
        next_cursor = encode_cursor(
            {"v": 1, "sort": "id", "q": normalized_query, "after": page[-1].pk},
            salt=SEARCH_CURSOR_SALT,
        )
    return SearchResponse(
        items=[anime_summary(anime) for anime in page],
        total=total,
        next_cursor=next_cursor,
    )


@router.post("", response={201: AnimeDetail}, auth=session_auth)
def create_anime(request, payload: AnimeCreateRequest):
    try:
        anime = create_manual_anime(
            actor=request.user,
            title_display=payload.title_display,
            title_original=payload.title_original,
            alternative_titles=payload.alternative_titles,
            synopsis=payload.synopsis,
            cover_url=payload.cover_url or "",
            format=payload.format.value,
            release_status=payload.release_status.value,
            start_date=payload.start_date,
            end_date=payload.end_date,
            episode_count=payload.episode_count,
            duration_minutes=payload.duration_minutes,
            adult_content=payload.adult_content,
            genre_slugs=payload.genre_slugs,
        )
    except CatalogPermissionError as exc:
        raise HttpError(403, "Permesso negato.") from exc
    except CatalogValidationError as exc:
        raise HttpError(400, str(exc)) from exc

    anime = _prefetched_anime().get(pk=anime.pk)
    return Status(201, _detail(anime))


@router.get("/genres", response=list[GenreOut], auth=session_auth)
def list_genres(request):
    return [
        GenreOut(slug=genre.slug, display_name=genre.display_name)
        for genre in Genre.objects.order_by("display_name")
    ]


@router.get("/{anime_id}", response=AnimeDetail, auth=session_auth)
def get_anime(request, anime_id: int):
    try:
        anime = _prefetched_anime().get(pk=anime_id)
    except Anime.DoesNotExist as exc:
        raise HttpError(404, "Anime non trovato.") from exc
    return _detail(anime)
