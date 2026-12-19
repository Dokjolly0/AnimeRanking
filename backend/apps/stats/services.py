"""Dashboard e statistiche personali di base (v0.1).

Tutti i calcoli sono eseguiti dal backend sui soli record dell'utente e non
usano dati di altri utenti.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.core.exceptions import ObjectDoesNotExist
from django.db.models import Avg, Case, IntegerField, Prefetch, When
from django.utils import timezone

from apps.catalog.models import Genre
from apps.library.models import UserActivity, UserAnime
from apps.library.services import tenths_to_score

TOP_GENRE_MIN_RATED = 3
DASHBOARD_LIST_LIMIT = 5
ACTIVITY_MONTHS = 12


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


def effective_timezone(user) -> ZoneInfo:
    """Timezone IANA dell'utente; fallback UTC se non valida (plan.md §10.2)."""
    name = getattr(user, "timezone", "") or "UTC"
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, KeyError):
        return ZoneInfo("UTC")


def _shift_month(year: int, month: int, delta: int) -> tuple[int, int]:
    index = year * 12 + (month - 1) + delta
    return index // 12, index % 12 + 1


def _monthly_activity(user, tz: ZoneInfo) -> list[dict]:
    now_local = timezone.now().astimezone(tz)
    months: list[tuple[int, int]] = []
    for delta in range(-(ACTIVITY_MONTHS - 1), 1):
        months.append(_shift_month(now_local.year, now_local.month, delta))
    buckets = {
        f"{year:04d}-{month:02d}": {
            "month": f"{year:04d}-{month:02d}",
            "completions": 0,
            "status_changes": 0,
        }
        for year, month in months
    }
    first_year, first_month = months[0]
    first_local = datetime(first_year, first_month, 1, tzinfo=tz)
    events = UserActivity.objects.filter(
        user=user,
        event_type__in=[UserActivity.EventType.CREATED, UserActivity.EventType.STATUS_CHANGED],
        created_at__gte=first_local.astimezone(UTC),
    ).order_by("created_at", "id")
    for event in events:
        local = event.created_at.astimezone(tz)
        key = f"{local.year:04d}-{local.month:02d}"
        bucket = buckets.get(key)
        if bucket is None:
            continue
        payload = event.payload_minimal if isinstance(event.payload_minimal, dict) else {}
        if event.event_type == UserActivity.EventType.STATUS_CHANGED:
            bucket["status_changes"] += 1
            if payload.get("to") == UserAnime.Status.COMPLETED:
                bucket["completions"] += 1
        elif event.event_type == UserActivity.EventType.CREATED:
            if payload.get("status") == UserAnime.Status.COMPLETED:
                bucket["completions"] += 1
    return [buckets[f"{year:04d}-{month:02d}"] for year, month in months]


def _external_rating_for(anime) -> tuple[Decimal | None, str | None]:
    for ref in sorted(anime.external_refs.all(), key=lambda row: row.id):
        try:
            rating = ref.rating
        except (ObjectDoesNotExist, AttributeError):
            continue
        if rating.normalized_score is not None:
            return Decimal(rating.normalized_score), ref.provider
    return None, None


def get_personal_stats(user) -> dict:
    tz = effective_timezone(user)
    base = UserAnime.objects.filter(user=user)
    counts = _counts_for(base)
    counts["favorites"] = base.filter(favorite=True).count()
    counts["total"] = base.count()

    entries = list(
        base.select_related("anime").prefetch_related(
            "anime__genres", "anime__external_refs__rating", "cycles"
        )
    )

    episodes_watched = 0
    estimated_minutes = 0
    entries_without_duration = 0
    score_counts: dict[int, int] = defaultdict(int)
    genre_buckets: dict[str, dict] = {}
    completed_genre_counts: dict[str, dict] = {}
    completion_days: list[int] = []
    comparison_items: list[dict] = []

    for entry in entries:
        cycles = list(entry.cycles.all())
        # Episodi complessivi: somma di tutti i cicli di visione tracciati
        # (inclusi i rewatch); fallback al progresso corrente per dati legacy.
        total_progress = sum(cycle.progress for cycle in cycles) if cycles else entry.progress
        episodes_watched += total_progress
        if entry.anime.duration_minutes is not None:
            estimated_minutes += total_progress * entry.anime.duration_minutes
        elif total_progress > 0:
            entries_without_duration += 1
        if entry.status == UserAnime.Status.COMPLETED:
            for genre in entry.anime.genres.all():
                bucket = completed_genre_counts.setdefault(
                    genre.slug, {"genre": genre, "count": 0}
                )
                bucket["count"] += 1
        if (
            entry.started_on is not None
            and entry.completed_on is not None
            and entry.completed_on >= entry.started_on
        ):
            completion_days.append((entry.completed_on - entry.started_on).days)
        if entry.score_tenths is not None:
            score_counts[entry.score_tenths] += 1
            for genre in entry.anime.genres.all():
                bucket = genre_buckets.setdefault(
                    genre.slug, {"genre": genre, "total": 0, "count": 0}
                )
                bucket["total"] += entry.score_tenths
                bucket["count"] += 1
            external_score, provider = _external_rating_for(entry.anime)
            if external_score is not None:
                personal_score = Decimal(entry.score_tenths) / Decimal("10")
                difference = (personal_score - external_score).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
                comparison_items.append(
                    {
                        "anime_id": entry.anime_id,
                        "title": entry.anime.title_display,
                        "personal_score": float(personal_score),
                        "external_score": float(external_score),
                        "external_provider": provider,
                        "difference": float(difference),
                        "_difference": difference,
                    }
                )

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

    qualified_preferences = [
        row for row in genre_preferences if row["rated_count"] >= TOP_GENRE_MIN_RATED
    ]

    most_watched_genre = None
    if completed_genre_counts:
        best = min(
            completed_genre_counts.values(),
            key=lambda bucket: (
                -bucket["count"],
                bucket["genre"].display_name.casefold(),
                bucket["genre"].slug,
            ),
        )
        most_watched_genre = {
            "genre": best["genre"],
            "completed_count": best["count"],
        }

    if completion_days:
        average_completion_days = _round_score(
            Decimal(sum(completion_days)) / Decimal(len(completion_days))
        )
    else:
        average_completion_days = None

    comparison_items.sort(
        key=lambda item: (
            -item["_difference"],
            item["title"].casefold(),
            item["anime_id"],
        )
    )
    above_count = sum(1 for item in comparison_items if item["_difference"] > 0)
    below_count = sum(1 for item in comparison_items if item["_difference"] < 0)
    equal_count = sum(1 for item in comparison_items if item["_difference"] == 0)
    average_difference = None
    if comparison_items:
        total_difference = sum(
            (item["_difference"] for item in comparison_items), Decimal("0")
        )
        average_difference = (
            total_difference / Decimal(len(comparison_items))
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    for item in comparison_items:
        item.pop("_difference", None)

    return {
        "counts": counts,
        "episodes_watched": episodes_watched,
        "estimated_minutes": estimated_minutes,
        "entries_without_duration": entries_without_duration,
        "average_score": _average_score(base),
        "score_distribution": distribution,
        "genre_preferences": genre_preferences,
        "qualified_genre_preferences": qualified_preferences,
        "most_watched_genre": most_watched_genre,
        "community_comparison": {
            "compared_count": len(comparison_items),
            "above_count": above_count,
            "below_count": below_count,
            "equal_count": equal_count,
            "average_difference": (
                float(average_difference) if average_difference is not None else None
            ),
            "items": comparison_items,
        },
        "monthly_activity": _monthly_activity(user, tz),
        "average_completion_days": (
            float(average_completion_days) if average_completion_days is not None else None
        ),
        "completion_samples": len(completion_days),
        "timezone": tz.key,
    }
