# Deployment e ambiente — v0.1

Stack di esecuzione: **Caddy** come unico servizio esposto, **Next.js** (`web`) per la UI, **Django** (`api`) per dominio/auth/admin/API e **PostgreSQL** (`db`) su rete interna. Non è previsto alcun worker/queue dedicato nella v0.1: manutenzione e cleanup usano management command lanciati da cron dell'host o manualmente.

## Servizi Compose

```text
Browser
  -> HTTPS/HTTP :80/:443 -> caddy
       -> "/" e pagine UI             -> web:3000 (Next.js standalone)
       -> "/api/v1/*", "/admin/*", "/static/*" -> api:8000 (Django + Gunicorn)
            -> db:5432 (PostgreSQL, nessuna porta pubblicata)
            -> provider esterno autorizzato, solo se configurato
       web -> api via rete interna (INTERNAL_API_URL), cookie utente inoltrato
```

File coinvolti:

- `compose.yaml` — servizi `caddy`, `api`, `web`, `db`, volumi e health check.
- `Caddyfile` — routing same-origin, header di sicurezza, compressione.
- `backend/Dockerfile` — immagine Python 3.11-slim, utente non root `app`, entrypoint che esegue `migrate` e `collectstatic` (fail-fast) e avvia Gunicorn.
- `backend/docker-entrypoint.sh` — migrazioni + statici una tantum, poi `exec` del comando.
- `frontend/Dockerfile` — build multi-stage Node 24 Alpine, output `standalone`, utente non root `nextjs`.
- `.env.example` — variabili documentate senza segreti reali.
- `backend/.dockerignore`, `frontend/.dockerignore` — esclusione di ambienti, cache, test e `.env`.

## Configurazione

```powershell
Copy-Item .env.example .env
# compilare .env con dominio, segreti e password reali (il file .env non va committato)
```

Variabili chiave: `APP_DOMAIN`, `APP_BASE_URL`, `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `INTERNAL_API_URL`, `NEXT_PUBLIC_APP_BASE_URL`. `DATABASE_URL` viene costruita da Compose a partire dalle variabili `POSTGRES_*`; se la password contiene caratteri non URL-safe, impostare esplicitamente `DATABASE_URL` e allineare `POSTGRES_PASSWORD`.

`config.settings.prod` richiede `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `APP_BASE_URL`, `DATABASE_URL` e fallisce subito se mancano. Cookie `__Host-`, HSTS, redirect HTTPS dietro Caddy e Argon2 sono attivi. `DJANGO_ALLOWED_HOSTS`, `APP_BASE_URL`/`APP_DOMAIN` e cookie devono essere coerenti.

## Avvio

```powershell
# validazione statica della configurazione (non richiede il daemon)
$env:POSTGRES_PASSWORD = "password-url-safe-di-prova"
docker compose config --quiet

# build e avvio su un host con Docker attivo
docker compose up -d --build
docker compose ps
docker compose logs -f api web caddy

# primo Super Admin (prompt interattivo; in automazione usare BOOTSTRAP_ADMIN_PASSWORD)
docker compose run --rm api python manage.py bootstrap_admin --username owner --email owner@example.com
```

Note operative:

- Le migrazioni sono eseguite dall'entrypoint di `api` come processo unico all'avvio; per rilasci con modifiche incompatibili usare strategia expand/contract (vedi `plan.md` §18.3) e backup preventivo.
- Solo `caddy` pubblica porte. `api`, `web` e `db` sono raggiungibili solo sulla rete interna di Compose.
- Volumi persistenti: `postgres_data`, `caddy_data`, `caddy_config`, `django_static`.
- Health check: `GET /api/v1/health/live` e `/api/v1/health/ready` su `api`; `GET /healthz` su `web`.
- Backup e restore: dump `pg_dump` cifrato con chiave gestita separatamente, prova di restore documentata; nessun restore da endpoint web.

## Verifica eseguita in questo task

- `docker compose config --quiet` con variabili d'ambiente di prova: **superato** (servizi `caddy`, `api`, `web`, `db`).
- Test statici di repository in `tests/test_deployment.py`.
- `pnpm build` verifica che l'output `standalone` di Next.js e la route `/healthz` vengano generati.
- La build delle immagini e lo smoke test dei container **non sono stati eseguiti in questo ambiente** perché il daemon Docker non era in esecuzione; vanno eseguiti su un host con Docker attivo o in CI con `docker compose up -d --build` prima del rilascio.
