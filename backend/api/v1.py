from __future__ import annotations

from ninja import NinjaAPI

from api.health import router as health_router

api = NinjaAPI(
    title="AnimeRank API",
    version="0.1.0",
    urls_namespace="v1",
    description="API REST interna di AnimeRank.",
)

api.add_router("/health", health_router)
