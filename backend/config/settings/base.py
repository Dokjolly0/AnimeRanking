"""Impostazioni comuni a tutti gli ambienti AnimeRank."""

from __future__ import annotations

import os
from datetime import timedelta
from pathlib import Path

import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent.parent

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-insecure-change-me")
DEBUG = os.environ.get("DJANGO_DEBUG", "0") == "1"

ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
    if host.strip()
]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sites",
    "allauth",
    "allauth.account",
    "allauth.headless",
    "allauth.mfa",
    "allauth.usersessions",
    "axes",
    "apps.accounts",
    "apps.catalog",
    "apps.library",
    "apps.ratings",
    "apps.tags",
    "apps.social",
    "apps.rankings",
    "apps.stats",
    "apps.ops",
]

SITE_ID = 1

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "allauth.usersessions.middleware.UserSessionsMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "axes.middleware.AxesMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
if DATABASE_URL:
    DATABASES = {
        "default": dj_database_url.parse(
            DATABASE_URL,
            conn_max_age=60,
            conn_health_checks=True,
        )
    }
else:
    # Fallback di sviluppo locale quando DATABASE_URL non è impostata.
    # In staging/produzione DATABASE_URL è obbligatoria (vedi prod.py).
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

AUTH_USER_MODEL = "accounts.User"

AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]

# --- Rate limiting / lockout (ADR-0005) -----------------------------------
# django-axes: 5 tentativi falliti / 15 minuti per coppia username+IP, lockout 429.
AXES_ENABLED = True
AXES_FAILURE_LIMIT = 5
AXES_COOLOFF_TIME = timedelta(minutes=15)
AXES_LOCKOUT_PARAMETERS = [["username", "ip_address"]]
AXES_RESET_ON_SUCCESS = True
AXES_HTTP_RESPONSE_CODE = 429
AXES_LOCKOUT_CALLABLE = "apps.accounts.lockout.lockout_response"
AXES_LOCKOUT_MESSAGE = "Troppi tentativi di accesso. Riprova più tardi."

# Throttle Django Ninja persistito su PostgreSQL (apps.accounts.throttling).
RATE_LIMIT_RATES = {
    "user": "120/min",  # mutazioni per utente autenticato (o IP se anonimo)
    "export": "10/hour",  # export JSON/CSV per utente
    "invite": "30/hour",  # riscatto inviti (per IP/utente)
}

# Sessioni: database, revocabili server-side (ADR-0002).
SESSION_ENGINE = "django.contrib.sessions.backends.db"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 60 * 60 * 24 * 14  # 14 giorni

# --- django-allauth -------------------------------------------------------
# Registrazione pubblica chiusa in v0.1: il primo account nasce da bootstrap_admin.
ACCOUNT_SIGNUP_ENABLED = False
ACCOUNT_LOGIN_METHODS = {"username"}
ACCOUNT_EMAIL_VERIFICATION = "optional"
ACCOUNT_UNIQUE_EMAIL = True
ACCOUNT_PREVENT_ENUMERATION = True
# Cambio/reset password revoca tutte le sessioni (ADR-0002).
ACCOUNT_LOGOUT_ON_PASSWORD_CHANGE = True
LOGIN_URL = "/login"
LOGIN_REDIRECT_URL = "/"
ACCOUNT_LOGOUT_REDIRECT_URL = "/"

# Solo client browser (cookie + CSRF same-origin): nessun token JWT in localStorage.
HEADLESS_ONLY = True
HEADLESS_CLIENTS = ["browser"]

# MFA TOTP + codici di recupero; nessun trust del browser che aggiri la MFA.
MFA_SUPPORTED_TYPES = ["totp", "recovery_codes"]
MFA_TOTP_ISSUER = "AnimeRank"
MFA_TRUST_ENABLED = False
# v0.1: attivazione TOTP dal flusso già autenticato senza round-trip email;
# da rivalutare quando sarà disponibile un flusso di reautenticazione completo in UI.
MFA_REAUTHENTICATION_REQUIRED = False

# Tracciamento sessioni per dispositivo per distinguere logout corrente e logout-all.
USERSESSIONS_TRACK_ACTIVITY = True

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "it-it"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# I segreti applicativi/configurazione provider vanno solo lato server.
APP_BASE_URL = os.environ.get("APP_BASE_URL", "http://localhost:8000").rstrip("/")
APP_BASE_PATH = os.environ.get("APP_BASE_PATH", "").strip().rstrip("/")
CATALOG_PROVIDER = os.environ.get("CATALOG_PROVIDER", "manual")
REGISTRATION_MODE = os.environ.get("REGISTRATION_MODE", "private")
LOG_LEVEL = os.environ.get("LOG_LEVEL", "info")
