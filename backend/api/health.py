from __future__ import annotations

from django.db import connection
from ninja import Router, Schema, Status

router = Router(tags=["health"])


class HealthResponse(Schema):
    status: str


@router.get("/live", response={200: HealthResponse}, auth=None)
def health_live(request) -> HealthResponse:
    """Liveness minimale: nessun dettaglio interno, nessun accesso al DB."""
    return HealthResponse(status="ok")


@router.get("/ready", response={200: HealthResponse, 503: HealthResponse}, auth=None)
def health_ready(request):
    """Readiness: verifica solo che il database risponda."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except Exception:  # pragma: no cover - dipende dallo stato del DB
        return Status(503, HealthResponse(status="unavailable"))
    return HealthResponse(status="ok")
