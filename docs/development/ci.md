# Integrazione continua (GitHub Actions) e test su PostgreSQL reale

Workflow: [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml). Si attiva su `push` verso `main` e su `pull_request`, con `concurrency` per annullare run obsoleti e permessi `contents: read`.

## Job

| Job | Runner | Cosa esegue |
| --- | --- | --- |
| `repository-tests` | `ubuntu-latest` | `python -m unittest discover -s tests -p "test_*.py"` (documentazione/ADR, deployment statico, script backup/restore mockati). |
| `backend` | `ubuntu-latest` + servizio `postgres:17-alpine` | Ruff, `manage.py check` e `makemigrations --check --dry-run` (settings `local`), `manage.py check --deploy` con variabili di produzione segnaposto, poi l'intera suite pytest con `--ds=config.settings.test_postgres` sul PostgreSQL reale del servizio (inclusi i test di concorrenza e il drift OpenAPI). |
| `frontend` | `ubuntu-latest` | `pnpm install --frozen-lockfile`, `pnpm lint`, `pnpm typecheck`, `pnpm check:api`, `pnpm build` (Node 24, pnpm 10.28.0). |
| `e2e` | `ubuntu-latest` (dopo `backend` e `frontend`) | Installa le dipendenze backend e frontend, `pnpm exec playwright install --with-deps chromium`, `pnpm test:e2e` (avvia da solo Django E2E su SQLite e Next dev; include axe-core e navigazione da tastiera); su fallimento carica `playwright-report` e `test-results`. |
| `docker` | `ubuntu-latest` | `docker build` di `backend/` e `frontend/` e `docker compose config --quiet` con variabili segnaposto. |

## Test backend su PostgreSQL reale

`config.settings.test_postgres` eredita da `config.settings.test` ma sostituisce `DATABASES` con `TEST_DATABASE_URL` (obbligatoria; errore `ImproperlyConfigured` se manca). Il servizio Postgres di CI espone `postgresql://postgres:postgres@localhost:5432/postgres`; pytest-django crea il database di test `test_postgres` (o analogo) e lo distrugge a fine suite.

In locale con Docker attivo:

```powershell
docker run -d --rm --name animerank-pg-test `
  -e POSTGRES_PASSWORD=postgres -e POSTGRES_USER=postgres -e POSTGRES_DB=postgres `
  -p 55432:5432 postgres:17-alpine

cd backend
$env:TEST_DATABASE_URL = "postgresql://postgres:postgres@localhost:55432/postgres"
.\.venv\Scripts\python.exe -m pytest --ds=config.settings.test_postgres -q
Remove-Item Env:TEST_DATABASE_URL
docker rm -f animerank-pg-test
```

### Test di concorrenza (`backend/tests/test_concurrency.py`)

Tutti i test del modulo sono marcati `django_db(transaction=True)` e `skipif(connection.vendor != "postgresql")`: su SQLite vengono saltati (`s`), su PostgreSQL girano davvero e verificano con thread concorrenti e `threading.Barrier`:

1. **Due `+1` paralleli con chiavi idempotenti distinte** → progresso finale `2`, versione `3`, due `IdempotencyKey`, nessuna persa/duplicata (lock di riga sulla entry).
2. **Due `+1` paralleli con la stessa `Idempotency-Key`** → stessa risposta, progresso `1`, versione `2`, una sola chiave registrata (idempotenza sotto concorrenza).
3. **Due Super Admin che tentano di degradarsi a vicenda in parallelo** → esattamente un successo e un `LastSuperAdminError`; resta un solo Super Admin attivo (protezione dell'ultimo Super Admin con lock transazionale).
4. **Sanità del voto** — controllo rapido di conversione `score` in `score_tenths` (indipendente dalla concorrenza).

### Esito verificato in locale

- PostgreSQL 17 in container (`docker run ... postgres:17-alpine`): **76 test passati** con `--ds=config.settings.test_postgres`, inclusi i 4 test di concorrenza (prima erano 72 su SQLite + 4 saltati su SQLite).
- Su SQLite: `pytest` → 72 passati + 4 saltati.

## Docker/Compose in CI

Il job `docker` valida solo build delle immagini e sintassi Compose, senza avviare lo stack. Lo smoke completo con stack attivo è stato eseguito in locale (vedi [`deployment.md`](deployment.md)): build `api`/`web`, `docker compose up -d`, health check di `api`/`web`/`db`, HTTPS locale di Caddy, `bootstrap_admin`, login browser through Caddy e backup/restore reale (vedi [`../operations/backup.md`](../operations/backup.md)).

## Note e limiti

- Il job `e2e` esegue gli E2E su SQLite (come in locale), non su PostgreSQL: la copertura PostgreSQL è affidata al job `backend`.
- I segreti di CI sono solo segnaposto per build/config; nessuna credenziale reale è nel workflow.
- I test Playwright in CI richiedono `--with-deps` per le librerie di sistema; in locale su Windows basta `pnpm exec playwright install chromium`.
