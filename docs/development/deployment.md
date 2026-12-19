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

Variabili chiave: `APP_DOMAIN`, `APP_BASE_URL`, `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `INTERNAL_API_URL`, `NEXT_PUBLIC_APP_BASE_URL`. `DJANGO_ALLOWED_HOSTS` deve includere anche `localhost` e `127.0.0.1` (oltre al dominio pubblico) perché l'health check interno del container `api` interroga `127.0.0.1:8000` con header `Host: localhost` e `X-Forwarded-Proto: https`. `DATABASE_URL` viene costruita da Compose a partire dalle variabili `POSTGRES_*`; se la password contiene caratteri non URL-safe, impostare esplicitamente `DATABASE_URL` e allineare `POSTGRES_PASSWORD`.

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

## Verifica eseguita

- `docker compose config --quiet` con variabili d'ambiente di prova: **superato** (servizi `caddy`, `api`, `web`, `db`).
- Test statici di repository in `tests/test_deployment.py`.
- `pnpm build` verifica che l'output `standalone` di Next.js e la route `/healthz` vengano generati.
- **Smoke reale con Docker Desktop attivo (eseguito in locale):**
  - `docker compose up -d --build` con `.env` di prova (`APP_DOMAIN=localhost`, `DJANGO_SETTINGS_MODULE=config.settings.prod`): immagini `api` e `web` costruite, stack avviato con `caddy`, `api`, `web`, `db` tutti `Up ... (healthy)` dopo migrazioni automatiche e `collectstatic`.
  - `curl -k https://localhost/api/v1/health/live` → `{"status":"ok"}` HTTP 200; `https://localhost/login` → 200; `http://localhost/login` → 308 redirect HTTPS; `https://localhost/explore` → 200.
  - `docker compose exec -e BOOTSTRAP_ADMIN_PASSWORD=... api python manage.py bootstrap_admin --username smoke_owner --email smoke_owner@example.com` → `Super Admin creato: smoke_owner (id=1)`.
  - Login reale in Chromium (Playwright) attraverso Caddy con certificato locale (`ignoreHTTPSErrors`): `https://localhost/login` → Dashboard, poi `/explore` e `/settings` con utente `smoke_owner` visibile. Il flusso esercita Next `web` → rewrite interno → `api` Gunicorn → PostgreSQL `db`, cookie `__Host-` e CSRF reali.
  - Backup/restore reale con `pg_dump`/`age`/`pg_restore`/`psql` sul database dello stack, descritto in [`../operations/backup.md`](../operations/backup.md).
- **Fix emersi dallo smoke:** l'health check del container `api` ora invia `Host: localhost` e `X-Forwarded-Proto: https` (con `DJANGO_ALLOWED_HOSTS` che include `localhost,127.0.0.1` in `.env.example`), perché `ALLOWED_HOSTS`/redirect HTTPS di produzione rifiutavano altrimenti la richiesta interna; il Caddyfile/redirect HTTP→HTTPS è stato verificato con 308.
- **Non coperto dallo smoke locale:** il job CI `docker` valida solo build e `config`; lo stack con un dominio pubblico e certificato ACME reale, la persistence dei volumi tra riavvii e il restore completo con chiave `gpg` restano da provare sull'host di produzione/staging.
