"""Produzione: fallisce subito se mancano configurazioni critiche."""

from __future__ import annotations

import os
from urllib.parse import urlsplit

import dj_database_url
from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403

DEBUG = False

if os.environ.get("CATALOG_PROVIDER", "manual").strip() == "fake":
    raise ImproperlyConfigured("CATALOG_PROVIDER=fake non è consentito in produzione.")


def _require_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ImproperlyConfigured(f"Variabile d'ambiente obbligatoria mancante: {name}")
    return value


SECRET_KEY = _require_env("DJANGO_SECRET_KEY")
ALLOWED_HOSTS = [h.strip() for h in _require_env("DJANGO_ALLOWED_HOSTS").split(",") if h.strip()]
APP_BASE_URL = _require_env("APP_BASE_URL").rstrip("/")
DATABASE_URL = _require_env("DATABASE_URL")
DATABASES = {
    "default": dj_database_url.parse(
        DATABASE_URL,
        conn_max_age=60,
        conn_health_checks=True,
    )
}

# Dietro Caddy (HTTPS -> HTTP interno).
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_NAME = "__Host-sessionid"
CSRF_COOKIE_NAME = "__Host-csrftoken"
# APP_BASE_URL può includere un sottopercorso (es. https://dominio/anime-ranking):
# CSRF_TRUSTED_ORIGINS accetta solo l'origine scheme://host[:port].
_app_base = urlsplit(APP_BASE_URL)
CSRF_TRUSTED_ORIGINS = [f"{_app_base.scheme}://{_app_base.netloc}"]

# Prefisso pubblico opzionale quando l'app è ospitata sotto un sottopercorso
# (Caddy rimuove il prefisso prima di inoltrare ad api; Django genera URL con
# FORCE_SCRIPT_NAME e serve gli statici sotto lo stesso prefisso).
APP_BASE_PATH = os.environ.get("APP_BASE_PATH", "").strip().rstrip("/")
if APP_BASE_PATH and not APP_BASE_PATH.startswith("/"):
    APP_BASE_PATH = f"/{APP_BASE_PATH}"
if APP_BASE_PATH:
    FORCE_SCRIPT_NAME = APP_BASE_PATH
    STATIC_URL = f"{APP_BASE_PATH}/static/"

SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"

_common_middleware = MIDDLEWARE  # noqa: F405
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.gzip.GZipMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    *_common_middleware[1:],
]

# Argon2 preferito; Django usa il primo hasher disponibile.
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
    "django.contrib.auth.hashers.ScryptPasswordHasher",
]
