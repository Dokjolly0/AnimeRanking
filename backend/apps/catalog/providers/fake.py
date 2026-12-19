"""Provider fittizio deterministico per test e sviluppo offline.

Non rappresenta dati reali: le fixture sono create dal progetto e sono usate
solo quando esplicitamente richieste (mai in produzione).
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

from apps.catalog.providers.base import (
    ProviderAnime,
    ProviderCapabilities,
    ProviderRankingPage,
    ProviderRating,
    RankingFilters,
    SearchPage,
    SearchQuery,
)


def default_fixtures() -> dict[str, ProviderAnime]:
    fetched = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)
    return {
        "fake-romance-1": ProviderAnime(
            provider="fake",
            external_id="fake-romance-1",
            title_display="Fixture Remake: Un Amore d'Inverno",
            title_original="Fixture Fuyu no Koi",
            synopsis="Fixture creata per i test di AnimeRank.",
            format="TV",
            release_status="FINISHED",
            start_date=date(2023, 1, 8),
            episode_count=12,
            duration_minutes=24,
            genres=["romance", "comedy"],
            rating=ProviderRating(
                raw_score=Decimal("8.7"),
                raw_scale_min=Decimal("0"),
                raw_scale_max=Decimal("10"),
                normalized_score=Decimal("8.70"),
                vote_count=1200,
                popularity=Decimal("500.00"),
                fetched_at=fetched,
            ),
            source_url="https://example.invalid/fake-romance-1",
        ),
        "fake-drama-1": ProviderAnime(
            provider="fake",
            external_id="fake-drama-1",
            title_display="Fixture Seconda: Silenzio in Città",
            title_original="Fixture Daini no Monogatari",
            synopsis="Seconda fixture deterministica per i test.",
            format="MOVIE",
            release_status="FINISHED",
            start_date=date(2021, 6, 1),
            duration_minutes=110,
            genres=["drama", "romance"],
            rating=ProviderRating(
                raw_score=Decimal("87"),
                raw_scale_min=Decimal("0"),
                raw_scale_max=Decimal("100"),
                normalized_score=Decimal("8.70"),
                vote_count=300,
                fetched_at=fetched,
            ),
            source_url="https://example.invalid/fake-drama-1",
        ),
    }


class FakeProvider:
    name = "fake"
    capabilities = ProviderCapabilities(
        search=True,
        genres=True,
        external_ratings=True,
        vote_counts=True,
        seasons=True,
        rankings=True,
        images=False,
        cache_allowed=False,
    )

    def __init__(self, fixtures: dict[str, ProviderAnime] | None = None) -> None:
        self._fixtures = dict(fixtures) if fixtures is not None else default_fixtures()

    def search(self, query: SearchQuery) -> SearchPage:
        needle = query.query.strip().casefold()
        items = [
            anime
            for anime in self._fixtures.values()
            if not needle
            or needle in anime.title_display.casefold()
            or needle in anime.title_original.casefold()
            or any(needle in external_id.casefold() for external_id in [anime.external_id])
        ]
        return SearchPage(items=items[: query.limit])

    def get_anime(self, external_id: str) -> ProviderAnime | None:
        return self._fixtures.get(external_id)

    def get_ranking(self, filters: RankingFilters) -> ProviderRankingPage | None:
        items = [
            anime
            for anime in self._fixtures.values()
            if anime.rating is not None
            and (not filters.genres or set(filters.genres) <= set(anime.genres))
        ]
        items.sort(key=lambda anime: (-(anime.rating.normalized_score or 0), anime.external_id))
        return ProviderRankingPage(
            items=items[: filters.limit],
            scope="fake-fixtures",
            total=len(items),
        )
