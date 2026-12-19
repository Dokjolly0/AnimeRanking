"""Sviluppo locale."""

from .base import *  # noqa: F403

DEBUG = True
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "testserver"]

# In sviluppo il browser chiama /api/* su Next (:3000), che inoltra a Django (:8000).
# L'origine del browser resta http://localhost:3000.
CSRF_TRUSTED_ORIGINS = ["http://localhost:3000", "http://127.0.0.1:3000"]
