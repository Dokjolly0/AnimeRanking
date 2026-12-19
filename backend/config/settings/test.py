"""Ambiente di test: SQLite in memoria, hashing veloce, nessun servizio esterno."""

from .base import *  # noqa: F403

DEBUG = False
SECRET_KEY = "test-secret-not-for-production"
ALLOWED_HOSTS = ["testserver", "localhost"]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
    }
}

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"

# Provider esterno mai attivo nei test di base: si usano adapter fittizi/manuali.
CATALOG_PROVIDER = "manual"

# La suite effettua molti login ravvicinati dallo stesso IP di test: i limiti
# di frequenza di django-allauth sono verificati in test dedicati, non qui.
ACCOUNT_RATE_LIMITS = False

# Limiti molto alti nella suite; i test di rate limiting usano override_settings.
RATE_LIMIT_RATES = {"user": "100000/min", "export": "100000/hour", "invite": "100000/hour"}
