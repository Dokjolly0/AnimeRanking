"""Ambiente E2E Playwright: SQLite dedicato, dati seed, nessun rate limit di test."""

from __future__ import annotations

import os
from pathlib import Path

from .local import *  # noqa: F403

DEBUG = True
SECRET_KEY = "e2e-only-not-a-production-secret"
BASE_DIR = Path(__file__).resolve().parent.parent.parent
E2E_DB_PATH = os.environ.get("E2E_DB_PATH", str(BASE_DIR / "e2e.sqlite3"))
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": E2E_DB_PATH,
        "OPTIONS": {"timeout": 30},
    }
}

# WAL + busy_timeout: il dev server Django è multi-thread e il frontend può
# inviare richieste concorrenti (es. mutate + aggiornamenti sessione); senza
# WAL SQLite può rispondere "database is locked" in modo intermittente.
from django.db.backends.signals import connection_created  # noqa: E402


def _configure_sqlite_for_e2e(sender, connection, **kwargs) -> None:
    if connection.vendor != "sqlite":
        return
    with connection.cursor() as cursor:
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA busy_timeout=30000;")


connection_created.connect(
    _configure_sqlite_for_e2e,
    dispatch_uid="config.settings.e2e.sqlite_wal",
    weak=False,
)

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
ACCOUNT_RATE_LIMITS = False
RATE_LIMIT_RATES = {"user": "100000/min", "export": "100000/hour", "invite": "100000/hour"}

# Il codice TOTP appena usato per l'attivazione può essere riutilizzato nel login E2E.
CACHES = {"default": {"BACKEND": "django.core.cache.backends.dummy.DummyCache"}}

# Origini usate da Playwright (localhost:3000 e 127.0.0.1:3000).
CSRF_TRUSTED_ORIGINS = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]
