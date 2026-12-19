"""Contratto interno dei provider di catalogo (plan.md §14.3)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Protocol, runtime_checkable


@dataclass(frozen=True)
class ProviderCapabilities:
    search: bool = False
    genres: bool = False
    external_ratings: bool = False
    vote_counts: bool = False
    seasons: bool = False
    rankings: bool = False
    images: bool = False
    cache_allowed: bool = False


@dataclass(frozen=True)
class SearchQuery:
    query: str = ""
    limit: int = 20


@dataclass(frozen=True)
class ProviderRating:
    raw_score: Decimal | None = None
    raw_scale_min: Decimal | None = None
    raw_scale_max: Decimal | None = None
    normalized_score: Decimal | None = None
    vote_count: int | None = None
    popularity: Decimal | None = None
    fetched_at: datetime | None = None
    expires_at: datetime | None = None


@dataclass(frozen=True)
class ProviderAnime:
    provider: str
    external_id: str
    title_display: str
    title_original: str = ""
    synopsis: str = ""
    cover_url: str = ""
    format: str = "UNKNOWN"
    release_status: str = "UNKNOWN"
    start_date: date | None = None
    end_date: date | None = None
    episode_count: int | None = None
    duration_minutes: int | None = None
    adult_content: bool = False
    genres: list[str] = field(default_factory=list)
    rating: ProviderRating | None = None
    source_url: str = ""


@dataclass(frozen=True)
class SearchPage:
    items: list[ProviderAnime] = field(default_factory=list)
    next_cursor: str | None = None


@dataclass(frozen=True)
class RankingFilters:
    genres: tuple[str, ...] = ()
    limit: int = 20


@dataclass(frozen=True)
class ProviderRankingPage:
    items: list[ProviderAnime] = field(default_factory=list)
    scope: str = ""
    total: int | None = None


@runtime_checkable
class AnimeProvider(Protocol):
    name: str
    capabilities: ProviderCapabilities

    def search(self, query: SearchQuery) -> SearchPage: ...

    def get_anime(self, external_id: str) -> ProviderAnime | None: ...

    def get_ranking(self, filters: RankingFilters) -> ProviderRankingPage | None: ...
