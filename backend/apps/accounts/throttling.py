"""Throttle Django Ninja con contatori fixed-window persistiti su PostgreSQL.

Il database è condiviso tra i processi API (a differenza della cache LocMem),
quindi i limiti valgono anche con più worker Gunicorn/Uvicorn, senza Redis in v0.1.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from ninja.throttling import BaseThrottle

from apps.accounts.models import RateLimitCounter

MUTATING_METHODS = ("POST", "PUT", "PATCH", "DELETE")
DEFAULT_RATES = {"user": "120/min", "export": "10/hour", "invite": "30/hour"}
PERIOD_SECONDS = {
    "s": 1,
    "sec": 1,
    "second": 1,
    "m": 60,
    "min": 60,
    "minute": 60,
    "h": 3600,
    "hour": 3600,
    "d": 86400,
    "day": 86400,
}


def parse_rate(rate: str) -> tuple[int, int]:
    """Converte una soglia tipo '120/min' o '10/hour' in (limite, secondi)."""
    amount_raw, _, period_raw = (rate or "").strip().partition("/")
    period = period_raw.strip().lower()
    if period not in PERIOD_SECONDS:
        raise ValueError(f"Periodo di rate limit non supportato: {rate!r}")
    amount = int(amount_raw)
    if amount < 1:
        raise ValueError(f"Limite di rate limit non valido: {rate!r}")
    return amount, PERIOD_SECONDS[period]


def client_ip(request) -> str:
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        return forwarded.split(",")[-1].strip()
    return request.META.get("REMOTE_ADDR", "unknown")


class DatabaseRateThrottle(BaseThrottle):
    """Throttle fixed-window su tabella ``rate_limit_counters``.

    - ``scope`` individua la soglia in ``settings.RATE_LIMIT_RATES``;
    - per le richieste autenticate il soggetto è l'utente (``user:<id>``),
      altrimenti l'IP client;
    - con ``methods`` vuoto/None vale per tutti i metodi (es. export), altrimenti
      solo per i metodi indicati (default: mutazioni).
    """

    def __init__(
        self,
        scope: str = "user",
        methods: tuple[str, ...] | None = MUTATING_METHODS,
    ) -> None:
        super().__init__()
        self.scope = scope
        self.methods = methods
        self._retry_after: float | None = None
        self._timer = time.time

    def _subject(self, request) -> str:
        user = getattr(request, "user", None)
        if user is not None and getattr(user, "is_authenticated", False):
            return f"user:{user.pk}"
        return f"ip:{client_ip(request)}"

    def _rate(self) -> tuple[int, int]:
        rates = getattr(settings, "RATE_LIMIT_RATES", None) or DEFAULT_RATES
        return parse_rate(rates.get(self.scope, DEFAULT_RATES.get(self.scope, "120/min")))

    def allow_request(self, request) -> bool:
        self._retry_after = None
        if self.methods is not None and request.method.upper() not in self.methods:
            return True

        limit, duration = self._rate()
        now = timezone.now()
        epoch = int(self._timer())
        window_epoch = (epoch // duration) * duration
        window_start = datetime.fromtimestamp(window_epoch, tz=UTC)
        window_end = window_start + timedelta(seconds=duration)
        subject = self._subject(request)

        for _attempt in range(3):
            try:
                with transaction.atomic():
                    counter = (
                        RateLimitCounter.objects.select_for_update()
                        .filter(
                            scope=self.scope,
                            subject=subject,
                            window_start=window_start,
                        )
                        .first()
                    )
                    if counter is None:
                        RateLimitCounter.objects.create(
                            scope=self.scope,
                            subject=subject,
                            window_start=window_start,
                            count=1,
                        )
                        return True
                    if counter.count >= limit:
                        self._retry_after = max(
                            1.0, (window_end - now).total_seconds()
                        )
                        return False
                    counter.count += 1
                    counter.save(update_fields=["count"])
                    return True
            except IntegrityError:
                # Corsa su una nuova finestra tra processi: ritenta lettura/lock.
                continue
        return False

    def wait(self) -> float | None:
        return self._retry_after
