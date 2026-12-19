"""Adapter del catalogo manuale locale.

Non è una fonte esterna: espone i record manuali dietro lo stesso contratto
dei provider, senza voti della community.
"""

from __future__ import annotations

from apps.catalog.models import Anime
from apps.catalog.providers.base import (
    ProviderAnime,
    ProviderCapabilities,
    ProviderRankingPage,
    RankingFilters,
    SearchPage,
    SearchQuery,
)


class ManualCatalogProvider:
    name = "manual"
    capabilities = ProviderCapabilities(
        search=True,
        genres=True,
        external_ratings=False,
        vote_counts=False,
        seasons=False,
        rankings=False,
        images=False,
        cache_allowed=False,
    )

    @staticmethod
    def _to_provider(anime: Anime) -> ProviderAnime:
        return ProviderAnime(
            provider="manual",
            external_id=f"manual-{anime.pk}",
            title_display=anime.title_display,
            title_original=anime.title_original,
            synopsis=anime.synopsis,
            cover_url=anime.cover_url,
            format=anime.format,
            release_status=anime.release_status,
            start_date=anime.start_date,
            end_date=anime.end_date,
            episode_count=anime.episode_count,
            duration_minutes=anime.duration_minutes,
            adult_content=anime.adult_content,
            genres=sorted(anime.genres.values_list("slug", flat=True)),
            rating=None,
        )

    def search(self, query: SearchQuery) -> SearchPage:
        queryset = Anime.objects.filter(origin=Anime.Origin.MANUAL).prefetch_related("genres")
        needle = query.query.strip()
        if needle:
            queryset = queryset.filter(title_display__icontains=needle)
        items = [self._to_provider(anime) for anime in queryset.order_by("id")[: query.limit]]
        return SearchPage(items=items)

    def get_anime(self, external_id: str) -> ProviderAnime | None:
        prefix = "manual-"
        if not external_id.startswith(prefix):
            return None
        try:
            anime_id = int(external_id.removeprefix(prefix))
        except ValueError:
            return None
        anime = (
            Anime.objects.filter(pk=anime_id, origin=Anime.Origin.MANUAL)
            .prefetch_related("genres")
            .first()
        )
        return self._to_provider(anime) if anime else None

    def get_ranking(self, filters: RankingFilters) -> ProviderRankingPage | None:
        return None
