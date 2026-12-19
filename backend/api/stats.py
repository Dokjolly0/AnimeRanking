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


class StatsResponse(APISchema):
    counts: StatsCounts
    episodes_watched: int
    estimated_minutes: int
    entries_without_duration: int
    average_score: float | None = None
    score_distribution: list[ScoreBucket]
    genre_preferences: list[GenrePreference]


@router.get("/me", response=StatsResponse, auth=session_auth)
def my_stats(request):
    data = get_personal_stats(request.user)
    return StatsResponse(
        counts=StatsCounts(**data["counts"]),
        episodes_watched=data["episodes_watched"],
        estimated_minutes=data["estimated_minutes"],
        entries_without_duration=data["entries_without_duration"],
        average_score=(float(data["average_score"]) if data["average_score"] is not None else None),
        score_distribution=[ScoreBucket.model_validate(row) for row in data["score_distribution"]],
        genre_preferences=[
            GenrePreference(
                genre=GenreOut(slug=row["genre"].slug, display_name=row["genre"].display_name),
                rated_count=row["rated_count"],
                average_score=float(row["average_score"]),
            )
            for row in data["genre_preferences"]
        ],
    )
