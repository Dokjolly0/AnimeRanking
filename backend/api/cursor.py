"""Cursore keyset opaco e firmato (ADR-0004)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from django.core import signing


class InvalidCursorError(ValueError):
    """Cursore manomesso, scaduto o non valido."""


def encode_cursor(payload: Mapping[str, Any], *, salt: str) -> str:
    return signing.dumps(dict(payload), salt=salt, compress=True)


def decode_cursor(cursor: str, *, salt: str, max_age: int | None = None) -> dict[str, Any]:
    try:
        data = signing.loads(cursor, salt=salt, max_age=max_age)
    except signing.BadSignature as exc:  # include SignatureExpired
        raise InvalidCursorError("Cursore non valido.") from exc
    if not isinstance(data, dict):
        raise InvalidCursorError("Cursore non valido.")
    return data
