from __future__ import annotations

from ninja import NinjaAPI
from ninja.errors import HttpError

from api.auth import router as auth_router
from api.catalog import router as catalog_router
from api.collections import router as collections_router
from api.community import anime_router as community_anime_router
from api.community import router as community_router
from api.dashboard import router as dashboard_router
from api.errors import handle_http_error
from api.health import router as health_router
from api.imports import router as imports_router
from api.invites import router as invites_router
from api.library import router as library_router
from api.me import router as me_router
from api.rankings import router as rankings_router
from api.ratings import library_router as ratings_library_router
from api.ratings import router as ratings_router
from api.social import me_router as social_me_router
from api.social import router as social_router
from api.stats import router as stats_router
from api.tags import library_router as tags_library_router
from api.tags import router as tags_router
from apps.accounts.throttling import DatabaseRateThrottle

api = NinjaAPI(
    title="AnimeRank API",
    version="0.1.0",
    urls_namespace="v1",
    description="API REST interna di AnimeRank.",
    throttle=DatabaseRateThrottle(scope="user"),
)


@api.exception_handler(HttpError)
def http_error_handler(request, exc: HttpError):
    return handle_http_error(request, exc)


api.add_router("/health", health_router)
api.add_router("/auth", auth_router)
api.add_router("/me", me_router)
api.add_router("/anime", catalog_router)
api.add_router("/anime", community_anime_router)
api.add_router("/library", library_router)
api.add_router("/library", ratings_library_router)
api.add_router("/library", tags_library_router)
api.add_router("/rankings", rankings_router)
api.add_router("/collections", collections_router)
api.add_router("", ratings_router)
api.add_router("", tags_router)
api.add_router("/dashboard", dashboard_router)
api.add_router("/stats", stats_router)
api.add_router("/imports", imports_router)
api.add_router("/invites", invites_router)
api.add_router("/me", social_me_router)
api.add_router("", social_router)
api.add_router("", community_router)
