from __future__ import annotations

from ninja import NinjaAPI

from api.auth import router as auth_router
from api.health import router as health_router
from api.me import router as me_router

api = NinjaAPI(
    title="AnimeRank API",
    version="0.1.0",
    urls_namespace="v1",
    description="API REST interna di AnimeRank.",
)

api.add_router("/health", health_router)
api.add_router("/auth", auth_router)
api.add_router("/me", me_router)
