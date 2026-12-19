# AnimeRank

Anime tracker personale con ranking flessibili — web app self-hosted.

> Stato: implementazione avviata secondo [`plan.md`](plan.md) v1.2. Il progetto è in sviluppo: la v0.1 (Tracker personale) è in costruzione.

## Stack

- **Frontend:** Next.js + TypeScript, Tailwind CSS + shadcn/ui
- **Backend:** Django + API REST Django Ninja
- **Autenticazione:** Django + `django-allauth`
- **Database:** PostgreSQL
- **Reverse proxy:** Caddy
- **Deployment:** Docker Compose
- **Test:** pytest + Playwright

## Struttura

```text
anime-rank/
  backend/      # Django: dominio, auth, admin, API OpenAPI
  frontend/     # Next.js: solo presentazione
  docs/         # documentazione operativa e ADR
  tests/        # test di repository/documentazione
  plan.md       # specifica funzionale e piano
```

## Documentazione

- [`docs/README.md`](docs/README.md) — indice documentazione e processo ADR
- [`docs/adr/README.md`](docs/adr/README.md) — decisioni architetturali
- [`docs/development/backend.md`](docs/development/backend.md) — setup e test backend
- [`docs/development/auth.md`](docs/development/auth.md) — autenticazione, sessioni, MFA, logout e protezione Django Admin
- [`docs/development/roles.md`](docs/development/roles.md) — ruoli nativi Django, service di gestione utenti e protezione ultimo Super Admin
- [`docs/development/catalog.md`](docs/development/catalog.md) — catalogo manuale, normalizzazione titoli, ricerca con cursore firmato e aggiunta rapida
- [`docs/development/providers.md`](docs/development/providers.md) — contratto provider, `FakeProvider`, punteggi esterni normalizzati e stato del gate
- [`docs/development/library.md`](docs/development/library.md) — tracker personale, progresso atomico/idempotente, voto in decimi, versione ottimistica e lista con cursore firmato
- [`docs/development/rankings.md`](docs/development/rankings.md) — ranking personale ed esterno, filtri AND/OR, tie-break deterministici, cursore firmato e scope
- [`docs/development/export.md`](docs/development/export.md) — export JSON versionato dei dati personali, schema e isolamento
- [`docs/development/dashboard-stats.md`](docs/development/dashboard-stats.md) — dashboard, conteggi, watchlist, genere preferito e statistiche di base
- [`docs/development/rate-limiting.md`](docs/development/rate-limiting.md) — lockout login con django-axes, throttle DB-backed, 429 e cleanup
- [`docs/development/contract.md`](docs/development/contract.md) — contratto OpenAPI versionato, export schema e client TypeScript generato
- [`docs/development/e2e.md`](docs/development/e2e.md) — test end-to-end Playwright (backend + frontend reali, MFA, export, mobile 360 px)
- [`docs/development/ci.md`](docs/development/ci.md) — GitHub Actions, test backend su PostgreSQL reale e test di concorrenza
- [`docs/operations/backup.md`](docs/operations/backup.md) — backup PostgreSQL cifrato, gestione chiave, restore-check su database isolato
- [`docs/development/frontend.md`](docs/development/frontend.md) — setup, comandi e convenzioni frontend
- [`docs/development/deployment.md`](docs/development/deployment.md) — Docker Compose, Caddy, variabili d'ambiente e avvio
- [`plan.md`](plan.md) — specifica completa

## Avvio rapido backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pytest
python manage.py check
```

Per creare il primo Super Admin: `python manage.py bootstrap_admin --username owner --email owner@example.com` (password richiesta in modo interattivo).

## Avvio rapido frontend

Con backend Django avviato su `http://localhost:8000`:

```powershell
cd frontend
pnpm install --frozen-lockfile
pnpm dev
```

Aprire `http://localhost:3000` (redirect a `/login` senza sessione; Next inoltra `/api/*` a Django in sviluppo).
Verifiche: `pnpm lint`, `pnpm typecheck`, `pnpm build`, `pnpm check:api`.
Test end-to-end (avvia da solo backend Django E2E + frontend): `pnpm exec playwright install chromium` una tantum, poi `pnpm test:e2e`.

## Test di repository

```powershell
python -m unittest discover -s tests -p "test_*.py"
```
