"""Risposta di lockout per django-axes: 429 JSON con Retry-After."""

from __future__ import annotations

import uuid

from axes.helpers import get_cool_off
from django.http import HttpRequest, HttpResponse, JsonResponse

DEFAULT_RETRY_AFTER = 15 * 60


def lockout_response(
    request: HttpRequest,
    original_response: HttpResponse | None = None,
    credentials: dict | None = None,
) -> JsonResponse:
    cool_off = get_cool_off(request)
    retry_after = int(cool_off.total_seconds()) if cool_off else DEFAULT_RETRY_AFTER
    retry_after = max(1, retry_after)
    response = JsonResponse(
        {
            "error": {
                "code": "RATE_LIMITED",
                "message": "Troppi tentativi di accesso. Riprova più tardi.",
                "requestId": uuid.uuid4().hex,
                "details": {"retryAfter": retry_after},
            }
        },
        status=429,
    )
    response["Retry-After"] = str(retry_after)
    response["Cache-Control"] = "no-store"
    return response
