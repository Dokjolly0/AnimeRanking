from __future__ import annotations

import uuid

from django.http import JsonResponse
from ninja.errors import HttpError

DEFAULT_CODES = {
    400: "VALIDATION_ERROR",
    401: "UNAUTHENTICATED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    409: "CONFLICT",
    422: "VALIDATION_ERROR",
    429: "RATE_LIMITED",
    502: "PROVIDER_UNAVAILABLE",
    503: "PROVIDER_UNAVAILABLE",
    500: "INTERNAL_ERROR",
}


def error_response(request, *, status: int, code: str, message: str, details=None) -> JsonResponse:
    error: dict = {
        "code": code,
        "message": message,
        "requestId": getattr(request, "request_id", None) or uuid.uuid4().hex,
    }
    if details is not None:
        error["details"] = details
    return JsonResponse({"error": error}, status=status)


def handle_http_error(request, exc: HttpError) -> JsonResponse:
    detail = exc.args[1] if len(exc.args) > 1 else None
    if isinstance(detail, dict):
        code = str(detail.get("code") or DEFAULT_CODES.get(exc.status_code, "ERROR"))
        message = str(detail.get("message") or "Richiesta non valida.")
        details = detail.get("details")
    else:
        code = DEFAULT_CODES.get(exc.status_code, "ERROR")
        message = str(detail) if detail is not None else "Richiesta non valida."
        details = None
    return error_response(
        request,
        status=exc.status_code,
        code=code,
        message=message,
        details=details,
    )


def handle_unhandled_exception(request, exc: Exception) -> JsonResponse:
    return error_response(
        request,
        status=500,
        code="INTERNAL_ERROR",
        message="Errore interno.",
    )
