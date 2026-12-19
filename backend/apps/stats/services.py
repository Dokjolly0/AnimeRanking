"""Dashboard e statistiche personali di base (v0.1).

Tutti i calcoli sono eseguiti dal backend sui soli record dell'utente e non
usano dati di altri utenti.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from django.db.models import Avg, Case, IntegerField, Prefetch, When

from apps.catalog.models import Genre
from apps.library.models import UserAnime
from apps.library.services import tenths_to_score

TOP_GENRE_MIN_RATED = 3
DASHBOARD_LIST_LIMIT = 5


def _round_score(value: Decimal | float | None) -> Decimal | None:
    if value is None:
        return None
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _counts_for(queryset) -> dict[str, int]:
    return {
        "planning": queryset.filter(status=UserAnime.Status.PLANNING).count(),
        "watching": queryset.filter(status=UserAnime.Status.WATCHING).count(),
        "completed": queryset.filter(status=UserAnime.Status.COMPLETED).count(),
        "paused": queryset.filter(status=UserAnime.Status.PAUSED).count(),
        "dropped": queryset.filter(status=UserAnime.Status.DROPPED).count(),
    }


def _average_score(queryset) -> Decimal | None:
    average = queryset.filter(score_tenths__isnull=False).aggregate(average=Avg("score_tenths"))[
        "average"
    ]
    if average is None:
        return None
    return _round_score(Decimal(str(average)) / Decimal("10"))


@dataclass
class DashboardData:
    counts: dict[str, int]
    average_score: Decimal | None
    watching: list[UserAnime]
    watchlist_next: list[UserAnime]
    top_genre: dict | None


def get_dashboard(user) -> DashboardData:
    base = UserAnime.objects.filter(user=user)
    counts = _counts_for(base)
    counts["favorites"] = base.filter(favorite=True).count()
    counts["rated"] = base.filter(score_tenths__isnull=False).count()
    counts["total"] = base.count()

    entries = base.select_related("anime").prefetch_related(
        Prefetch("anime__genres", queryset=Genre.objects.order_by("display_name"))
    )
    watching = list(
        entries.filter(status=UserAnime.Status.WATCHING).order_by("-updated_at", "-id")[
            :DASHBOARD_LIST_LIMIT
        ]
    )
    watchlist_next = list(
        entries.filter(status=UserAnime.Status.PLANNING)
        .annotate(
            priority_order=Case(
                When(priority=UserAnime.Priority.HIGH, then=0),
                When(priority=UserAnime.Priority.NORMAL, then=1),
                default=2,
                output_field=IntegerField(),
            )
        )
        .order_by("priority_order", "-updated_at", "-id")[:DASHBOARD_LIST_LIMIT]
    )

    # Genere preferito: media dei voti personali sui titoli valutati; il
    # dashboard lo mostra solo con almeno 3 titoli valutati per non enfatizzare
    # campioni troppo piccoli.
    rated = list(
        base.filter(score_tenths__isnull=False)
        .select_related("anime")
        .prefetch_related("anime__genres")
    )
    genre_stats: dict[str, dict] = {}
    for entry in rated:
        for genre in entry.anime.genres.all():
            bucket = genre_stats.setdefault(
                genre.slug,
                {"genre": genre, "total": 0, "count": 0},
            )
            bucket["total"] += entry.score_tenths
            bucket["count"] += 1

    eligible = [bucket for bucket in genre_stats.values() if bucket["count"] >= TOP_GENRE_MIN_RATED]
    top_genre = None
    if eligible:
        best = min(
            eligible,
            key=lambda bucket: (
                -(bucket["total"] / bucket["count"]),
                bucket["genre"].display_name.casefold(),
                bucket["genre"].slug,
            ),
        )
        best_slug = best["genre"].slug
        top_entries = [
            entry
            for entry in rated
            if any(genre.slug == best_slug for genre in entry.anime.genres.all())
        ]
        top_entries.sort(
            key=lambda entry: (
                -entry.score_tenths,
                entry.anime.title_display.casefold(),
                entry.anime_id,
            )
        )
        top_genre = {
            "genre": best["genre"],
            "average_score": _round_score(
                Decimal(best["total"]) / Decimal(best["count"]) / Decimal("10")
            ),
            "rated_count": best["count"],
            "items": [
                {
                    "rank": index + 1,
                    "anime_id": entry.anime_id,
                    "title": entry.anime.title_display,
                    "score": float(tenths_to_score(entry.score_tenths)),
                }
                for index, entry in enumerate(top_entries[:DASHBOARD_LIST_LIMIT])
            ],
        }

    return DashboardData(
        counts=counts,
        average_score=_average_score(base),
        watching=watching,
        watchlist_next=watchlist_next,
        top_genre=top_genre,
    )


def get_personal_stats(user) -> dict:
    base = UserAnime.objects.filter(user=user)
    counts = _counts_for(base)
    counts["favorites"] = base.filter(favorite=True).count()
    counts["total"] = base.count()

    entries = list(base.select_related("anime").prefetch_related("anime__genres"))

    episodes_watched = 0
    estimated_minutes = 0
    entries_without_duration = 0
    score_counts: dict[int, int] = defaultdict(int)
    genre_buckets: dict[str, dict] = {}

    for entry in entries:
        episodes_watched += entry.progress
        if entry.anime.duration_minutes is not None:
            estimated_minutes += entry.progress * entry.anime.duration_minutes
        elif entry.progress > 0:
            entries_without_duration += 1
        if entry.score_tenths is not None:
            score_counts[entry.score_tenths] += 1
            for genre in entry.anime.genres.all():
                bucket = genre_buckets.setdefault(
                    genre.slug, {"genre": genre, "total": 0, "count": 0}
                )
                bucket["total"] += entry.score_tenths
                bucket["count"] += 1

    distribution = [
        {"score": float(tenths_to_score(tenths)), "count": count}
        for tenths, count in sorted(score_counts.items(), reverse=True)
    ]
    genre_preferences = [
        {
            "genre": bucket["genre"],
            "rated_count": bucket["count"],
            "average_score": _round_score(
                Decimal(bucket["total"]) / Decimal(bucket["count"]) / Decimal("10")
            ),
        }
        for bucket in genre_buckets.values()
    ]
    genre_preferences.sort(
        key=lambda row: (
            -row["average_score"],
            row["genre"].display_name.casefold(),
            row["genre"].slug,
        )
    )

    return {
        "counts": counts,
        "episodes_watched": episodes_watched,
        "estimated_minutes": estimated_minutes,
        "entries_without_duration": entries_without_duration,
        "average_score": _average_score(base),
        "score_distribution": distribution,
        "genre_preferences": genre_preferences,
    }
