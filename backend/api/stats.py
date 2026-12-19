from __future__ import annotations

from ninja import Router
from ninja.security import SessionAuth

from api.catalog import GenreOut
from api.schemas import APISchema
from apps.stats.services import get_personal_stats

router = Router(tags=["stats"], by_alias=True)
session_auth = SessionAuth()


class StatsCounts(APISchema):
    planning: int
    watching: int
    completed: int
    paused: int
    dropped: int
    favorites: int
    total: int


class ScoreBucket(APISchema):
    score: float
    count: int


class GenrePreference(APISchema):
    genre: GenreOut
    rated_count: int
    average_score: float


class MostWatchedGenre(APISchema):
    genre: GenreOut
    completed_count: int


class CommunityComparisonItem(APISchema):
    anime_id: int
    title: str
    personal_score: float
    external_score: float
    external_provider: str | None = None
    difference: float


class CommunityComparison(APISchema):
    compared_count: int
    above_count: int
    below_count: int
    equal_count: int
    average_difference: float | None = None
    items: list[CommunityComparisonItem]


class MonthlyActivityBucket(APISchema):
    month: str
    completions: int
    status_changes: int


class StatsResponse(APISchema):
    counts: StatsCounts
    episodes_watched: int
    estimated_minutes: int
    entries_without_duration: int
    average_score: float | None = None
    score_distribution: list[ScoreBucket]
    genre_preferences: list[GenrePreference]
    qualified_genre_preferences: list[GenrePreference]
    most_watched_genre: MostWatchedGenre | None = None
    community_comparison: CommunityComparison
    monthly_activity: list[MonthlyActivityBucket]
    average_completion_days: float | None = None
    completion_samples: int
    timezone: str


def _genre_preference(row) -> GenrePreference:
    return GenrePreference(
        genre=GenreOut(slug=row["genre"].slug, display_name=row["genre"].display_name),
        rated_count=row["rated_count"],
        average_score=float(row["average_score"]),
    )


@router.get("/me", response=StatsResponse, auth=session_auth)
def my_stats(request):
    data = get_personal_stats(request.user)
    most_watched = data["most_watched_genre"]
    return StatsResponse(
        counts=StatsCounts(**data["counts"]),
        episodes_watched=data["episodes_watched"],
        estimated_minutes=data["estimated_minutes"],
        entries_without_duration=data["entries_without_duration"],
        average_score=(float(data["average_score"]) if data["average_score"] is not None else None),
        score_distribution=[ScoreBucket.model_validate(row) for row in data["score_distribution"]],
        genre_preferences=[_genre_preference(row) for row in data["genre_preferences"]],
        qualified_genre_preferences=[
            _genre_preference(row) for row in data["qualified_genre_preferences"]
        ],
        most_watched_genre=(
            MostWatchedGenre(
                genre=GenreOut(
                    slug=most_watched["genre"].slug,
                    display_name=most_watched["genre"].display_name,
                ),
                completed_count=most_watched["completed_count"],
            )
            if most_watched is not None
            else None
        ),
        community_comparison=CommunityComparison.model_validate(data["community_comparison"]),
        monthly_activity=[
            MonthlyActivityBucket.model_validate(row) for row in data["monthly_activity"]
        ],
        average_completion_days=data["average_completion_days"],
        completion_samples=data["completion_samples"],
        timezone=data["timezone"],
    )
