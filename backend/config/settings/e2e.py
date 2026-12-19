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
    }
}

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
