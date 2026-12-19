from __future__ import annotations

from ninja import Router
from ninja.security import SessionAuth

from api.catalog import GenreOut
from api.library import LibraryItemOut, library_item
from api.schemas import APISchema
from apps.stats.services import get_dashboard

router = Router(tags=["dashboard"], by_alias=True)
session_auth = SessionAuth()


class DashboardCounts(APISchema):
    planning: int
    watching: int
    completed: int
    paused: int
    dropped: int
    favorites: int
    rated: int
    total: int


class DashboardTopItem(APISchema):
    rank: int
    anime_id: int
    title: str
    score: float


class DashboardTopGenre(APISchema):
    genre: GenreOut
    average_score: float
    rated_count: int
    items: list[DashboardTopItem]


class DashboardResponse(APISchema):
    counts: DashboardCounts
    average_score: float | None = None
    watching: list[LibraryItemOut]
    watchlist_next: list[LibraryItemOut]
    top_by_favorite_genre: DashboardTopGenre | None = None


@router.get("", response=DashboardResponse, auth=session_auth)
def dashboard_view(request):
    data = get_dashboard(request.user)
    top_genre = None
    if data.top_genre is not None:
        top_genre = DashboardTopGenre(
            genre=GenreOut(
                slug=data.top_genre["genre"].slug,
                display_name=data.top_genre["genre"].display_name,
            ),
            average_score=float(data.top_genre["average_score"]),
            rated_count=data.top_genre["rated_count"],
            items=[DashboardTopItem.model_validate(item) for item in data.top_genre["items"]],
        )
    return DashboardResponse(
        counts=DashboardCounts(**data.counts),
        average_score=float(data.average_score) if data.average_score is not None else None,
        watching=[library_item(entry) for entry in data.watching],
        watchlist_next=[library_item(entry) for entry in data.watchlist_next],
        top_by_favorite_genre=top_genre,
    )
