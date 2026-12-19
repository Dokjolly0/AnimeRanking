# Backend — sviluppo e test

Backend: Python + Django (LTS corrente verificata: 5.2.x), API REST Django Ninja, PostgreSQL in produzione/staging. In sviluppo locale senza `DATABASE_URL` viene usato SQLite come fallback; i test unitari usano SQLite in memoria. I test su PostgreSQL reale (inclusi i test di concorrenza con lock di riga) si eseguono con `--ds=config.settings.test_postgres` e `TEST_DATABASE_URL`, in locale con un container `postgres:17-alpine` o in CI: dettagli in [`ci.md`](ci.md).

## Requisiti

- Python 3.11+ (testato con 3.11.9)
- `pip` e `venv` (in alternativa `uv` o strumento equivalente)
- PowerShell o shell POSIX

## Setup

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
```

Su Linux/macOS: `source .venv/bin/activate`.

## Comandi utili

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate
pytest
ruff check .
python -m unittest discover -s ..\tests -p "test_*.py"
```

## Struttura

```text
backend/
  manage.py
  pyproject.toml
  config/                 # settings (base/local/test/prod), urls, asgi, wsgi
  api/                    # NinjaAPI, router health e in futuro router di dominio
  apps/
    accounts/             # utente custom, bootstrap_admin, in seguito auth/ruoli
  tests/                  # pytest + pytest-django
```

## Impostazioni

- `config.settings.local` — default di `manage.py`, `DEBUG=True`, host locali.
- `config.settings.test` — usato da pytest: SQLite in memoria, hashing veloce, email in memoria, provider manuale, rate limit alti.
- `config.settings.test_postgres` — eredita da `test` e usa `TEST_DATABASE_URL` per girare l'intera suite su PostgreSQL reale (usato dal job `backend` di CI; vedi [`ci.md`](ci.md)).
- `config.settings.e2e` — usato da Playwright: SQLite dedicato ricreato a ogni run, `DummyCache`, rate limit alti, `seed_e2e` (vedi [`e2e.md`](e2e.md)).
- `config.settings.prod` — richiede `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `APP_BASE_URL`, `DATABASE_URL`; fallisce subito se mancano. Cookie `__Host-`, HSTS, redirect HTTPS dietro Caddy, Argon2.

Variabili lette da `base.py`: `DJANGO_SECRET_KEY`, `DJANGO_DEBUG`, `DJANGO_ALLOWED_HOSTS`, `DATABASE_URL`, `APP_BASE_URL`, `CATALOG_PROVIDER`, `REGISTRATION_MODE`, `LOG_LEVEL`. Per il bootstrap: `BOOTSTRAP_ADMIN_USERNAME`, `BOOTSTRAP_ADMIN_EMAIL`, `BOOTSTRAP_ADMIN_PASSWORD` (solo automazione/test; in produzione preferire il prompt interattivo).

## API esistenti

- `GET /api/v1/health/live` — `200 {"status":"ok"}`, pubblico, non tocca il database.
- `GET /api/v1/health/ready` — verifica `SELECT 1` sul database; `200 {"status":"ok"}` oppure `503 {"status":"unavailable"}`, senza dettagli interni.
- `GET /api/v1/me` — profilo dell'utente autenticato (`401` senza sessione).
- `GET /api/v1/me/export` — export JSON versionato dei propri dati come allegato: vedi [`export.md`](export.md).
- `GET /api/v1/anime/search`, `GET /api/v1/anime/genres`, `GET /api/v1/anime/{id}`, `POST /api/v1/anime` — catalogo manuale, generi, ricerca con cursore firmato, aggiunta rapida per il proprietario: vedi [`catalog.md`](catalog.md) e [`providers.md`](providers.md) per `externalRating` e il gate provider.
- `GET/PUT/PATCH/DELETE /api/v1/library/{animeId}`, `POST /api/v1/library/{animeId}/progress`, `GET /api/v1/library` — tracker personale, progresso atomico idempotente, versione ottimistica e cursore firmato: vedi [`library.md`](library.md).
- `GET /api/v1/rankings` — ranking personale ed esterno, generale o per genere, filtri combinabili, tie-break deterministici, cursore firmato e scope dichiarato: vedi [`rankings.md`](rankings.md).
- `GET /api/v1/dashboard`, `GET /api/v1/stats/me` — riepilogo attività, prossimi dalla watchlist, top per genere preferito, statistiche di base: vedi [`dashboard-stats.md`](dashboard-stats.md).
- Autenticazione, MFA, logout e logout-all: vedi [`auth.md`](auth.md).

## Auth in sintesi

Stack: Django + `django-allauth` headless (client browser), sessioni DB, CSRF, MFA TOTP. Dettagli, endpoint e flussi in [`docs/development/auth.md`](auth.md). Django Admin è protetto dallo stesso flusso MFA: il login nativo `/admin/login/` è disabilitato/rediretto e `has_permission` richiede `is_staff` + MFA attiva.

## Contratto OpenAPI

Lo schema è generato da Django Ninja in `backend/openapi.json` con `python manage.py export_openapi` ed è verificato da `tests/test_openapi.py` (drift check). Il frontend genera i tipi da questo file; dettagli in [`contract.md`](contract.md).

## Rate limiting

Login protetto da `django-axes` (5 fallimenti/15 minuti per username+IP, lockout 429 JSON con `Retry-After`) e API protette da throttle Django Ninja persistito su PostgreSQL (`rate_limit_counters`): 120 mutazioni/minuto per utente, export 10/ora. Dettagli, soglie e comandi di cleanup in [`rate-limiting.md`](rate-limiting.md).

## Ruoli e permessi

Fonte unica: gruppi e permessi nativi Django. Gruppo `Admin` (view/change utenti ordinari), service transazionali per sospensione, riattivazione, cambio accessi ed eliminazione, protezione dell'ultimo Super Admin, restrizioni nel Django Admin. Dettagli in [`docs/development/roles.md`](roles.md).

## Utente custom e ruoli

`apps.accounts.User` estende `AbstractUser` e non ha una colonna `role`: il ruolo mostrato (`role_label`) è derivato da `is_superuser`/`is_staff` secondo ADR-0003. Campi aggiuntivi: `display_name`, `avatar_url`, `status` (`ACTIVE`/`SUSPENDED`/`DELETING`), `locale`, `timezone`, `created_at`, `updated_at`. Email unica e normalizzata.

## Bootstrap del Super Admin

```powershell
# interattivo: chiede la password senza eco
python manage.py bootstrap_admin --username owner --email owner@example.com

# automazione/test: password da variabile d'ambiente, non da argomento CLI
$env:BOOTSTRAP_ADMIN_PASSWORD = "UsaUnaPasswordRobusta!2026"
python manage.py bootstrap_admin --username owner --email owner@example.com
```

Il comando valida email/username con `full_clean`, applica i validatori password di Django e rifiuta di creare un secondo Super Admin senza `--force`. Nessuna credenziale predefinita è inclusa nel repository.

## Test

I test backend sono in `backend/tests/`:

- `test_health.py` — endpoint live/ready, incluso il 503 senza leak.
- `test_accounts.py` — utente custom, assenza colonna `role`, etichette derivate.
- `test_bootstrap_admin.py` — creazione, rifiuto del secondo Super Admin, `--force`, email/password invalide, input non interattivo e prompt.

I test di repository (documentazione/ADR) sono in `tests/` alla radice.
