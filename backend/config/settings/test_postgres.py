"""Test di integrazione su PostgreSQL reale (CI o host con database di test)."""

from __future__ import annotations

import os

import dj_database_url
from django.core.exceptions import ImproperlyConfigured

from .test import *  # noqa: F403

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "").strip()
if not TEST_DATABASE_URL:
    raise ImproperlyConfigured(
        "TEST_DATABASE_URL è obbligatoria per config.settings.test_postgres "
        "(es. postgresql://postgres:postgres@localhost:5432/postgres)."
    )

DATABASES = {
    "default": dj_database_url.parse(
        TEST_DATABASE_URL,
        conn_max_age=0,
        conn_health_checks=False,
    )
}
