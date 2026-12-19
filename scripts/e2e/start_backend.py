#!/usr/bin/env python3
"""Avvia il backend Django per gli E2E Playwright su SQLite dedicato e dati seed.

Pensato per essere lanciato dal webServer di Playwright con il Python del venv backend.
Ogni avvio ricrea il database `backend/e2e.sqlite3` (o E2E_DB_PATH), applica le
migrazioni, esegue `seed_e2e` e avvia runserver su 127.0.0.1:8000.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
DB_PATH = Path(os.environ.get("E2E_DB_PATH", str(BACKEND / "e2e.sqlite3"))).resolve()

os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings.e2e"
os.environ["E2E_DB_PATH"] = str(DB_PATH)
os.environ.setdefault("DJANGO_DEBUG", "1")

# Database pulito a ogni esecuzione E2E.
for suffix in ("", "-wal", "-shm"):
    candidate = Path(str(DB_PATH) + suffix)
    if candidate.exists():
        candidate.unlink()

sys.path.insert(0, str(BACKEND))

import django  # noqa: E402

django.setup()

from django.core.management import call_command  # noqa: E402

call_command("migrate", interactive=False, verbosity=0)
call_command("seed_e2e", verbosity=0)
print(f"E2E backend pronto su http://127.0.0.1:8000 (db={DB_PATH})", flush=True)
call_command("runserver", "127.0.0.1:8000", use_reloader=False, verbosity=0)
