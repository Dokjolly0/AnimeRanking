# AnimeRank

Anime tracker personale con ranking flessibili — web app self-hosted.

> Stato: implementate **v0.1 (Tracker personale)**, **v0.2 (Valutazioni avanzate)**, **v0.3 (Collezioni, statistiche, import/export CSV, rewatch, ranking community/hidden gems)**, **v0.4 (Inviti, privacy, amicizie, blocchi e profili condivisi)**, **v0.5 (Ranking amici, community interna con consenso/soglia, confronto e moderazione)** e **v1.0 (consolidamento: dashboard admin e registro stato operativo)** secondo [`plan.md`](plan.md) v1.2, con una riserva esplicita: il **gate del provider esterno è ancora aperto** (ADR-0006), quindi ricerca/ranking/voti esterni funzionano solo su catalogo manuale e snapshot locali, non da una fonte esterna autorizzata. Dettagli e limiti in [Stato del progetto e limiti noti](#stato-del-progetto-e-limiti-noti).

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
- [`docs/development/secondary-ratings.md`](docs/development/secondary-ratings.md) — valutazioni secondarie per criterio, media e ranking per criterio (v0.2)
- [`docs/development/personal-tags.md`](docs/development/personal-tags.md) — tag personali privati, etichetta spoiler e filtri per libreria/ranking (v0.2)
- [`docs/development/reviews.md`](docs/development/reviews.md) — recensioni separate dalle note, flag spoiler e visibilità (v0.2)
- [`docs/development/collections.md`](docs/development/collections.md) — collezioni personali: ranking manuali, filtri dinamici salvati, versioni e cursori (v0.3)
- [`docs/development/advanced-stats.md`](docs/development/advanced-stats.md) — statistiche avanzate, eventi di attività, confronto community e pagina `/stats` (v0.3)
- [`docs/development/import-export.md`](docs/development/import-export.md) — export CSV con neutralizzazione formule e import JSON/CSV in anteprima/conferma (v0.3)
- [`docs/development/watch-cycles.md`](docs/development/watch-cycles.md) — cicli di visione e rewatch con storico, statistiche aggregate ed export/import (v0.3)
- [`docs/development/rankings-community-sources.md`](docs/development/rankings-community-sources.md) — ranking differenza community e hidden gems con soglie esplicite, scope e filtri (v0.3)
- [`docs/development/ops-configuration.md`](docs/development/ops-configuration.md) — configurazione piattaforma singleton e registro audit append-only (v0.4)
- [`docs/development/invites.md`](docs/development/invites.md) — inviti monouso, registrazione INVITE_ONLY, permessi, audit e rate limit (v0.4)
- [`docs/development/community-privacy.md`](docs/development/community-privacy.md) — privacy per sezione, amicizie, blocchi e profilo condiviso autorizzato (v0.4)
- [`docs/development/community-v05.md`](docs/development/community-v05.md) — voti amici e ranking, confronto/affinità, aggregato community con consenso e soglia, segnalazioni e moderazione (v0.5)
- [`docs/development/admin-dashboard.md`](docs/development/admin-dashboard.md) — dashboard Django Admin e registro stato backup/restore-check (v1.0)
- [`docs/development/deployment-vps.md`](docs/development/deployment-vps.md) — hosting su VPS con Caddy dell'host e sottopercorso (es. `https://alexviolatto.dev/anime-ranking/`)
- [`docs/operations/backup.md`](docs/operations/backup.md) — backup PostgreSQL cifrato, gestione chiave, restore-check su database isolato
- [`docs/operations/troubleshooting.md`](docs/operations/troubleshooting.md) — manutenzione, troubleshooting e recovery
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

## Avvio con Docker Compose

```powershell
Copy-Item .env.example .env
# compilare .env: dominio, DJANGO_SECRET_KEY, DJANGO_ALLOWED_HOSTS (includere localhost,127.0.0.1),
# APP_BASE_URL, NEXT_PUBLIC_APP_BASE_URL, POSTGRES_PASSWORD
docker compose up -d --build
docker compose ps                       # caddy, api, web, db healthy
docker compose exec api python manage.py bootstrap_admin --username owner --email owner@example.com
```

Lo stack espone solo Caddy (80/443), esegue migrazioni e `collectstatic` all'avvio di `api` e non include credenziali predefinite. Dettagli, TLS e variabili in [`docs/development/deployment.md`](docs/development/deployment.md).

## Manutenzione e recovery

- Cleanup periodico (manuale o cron dell'host): `docker compose exec api python manage.py cleanup_rate_limits` e `cleanup_idempotency_keys`.
- Backup cifrato giornaliero con chiave separata e restore-check trimestrale su DB isolato: [`docs/operations/backup.md`](docs/operations/backup.md).
- Troubleshooting, reset lockout, sessioni, `409`, aggiornamenti e procedura di recovery: [`docs/operations/troubleshooting.md`](docs/operations/troubleshooting.md).

## Test di repository

```powershell
python -m unittest discover -s tests -p "test_*.py"
```

## Stato del progetto e limiti noti

**Implementato e verificato:**
- **v0.1:** login/logout/MFA TOTP con `django-allauth` + protezione Django Admin, ruoli nativi Django e ultimo Super Admin protetto, catalogo manuale con ricerca/cursore firmato/quick-add proprietario, tracker personale con progresso atomico idempotente e versione ottimistica, ranking personale ed esterno su snapshot con filtri AND/OR e scope, dashboard/statistiche di base, export JSON, rate limiting su PostgreSQL, backup/restore cifrato, CI GitHub Actions, suite Playwright con axe e mobile 360 px.
- **v0.2:** valutazioni secondarie per criterio con media e ranking per criterio, tag personali privati con flag spoiler e filtri AND/OR/spoiler in libreria e ranking, recensioni separate dalle note con spoiler e visibilità (non ancora condivise).
- **v0.3:** collezioni personali (ranking manuali con riordino transazionale/versione e filtri dinamici salvati), statistiche avanzate timezone-aware (attività mensile da eventi reali, confronto community, generi qualificati, tempi di completamento), export CSV con neutralizzazione formule e import JSON/CSV in anteprima/conferma con strategie conflitti, cicli di visione/rewatch con storico, ranking differenza community e hidden gems con soglie esplicite.
- **v0.4:** configurazione piattaforma e audit append-only, inviti monouso con registrazione `INVITE_ONLY`, impostazioni privacy per sezione (default privati, consenso aggregato separato), amicizie con richieste/accettazione/rimozione, blocchi con revoca immediata, ricerca profili opt-in, profilo condiviso filtrato e pagine `/register`, `/community`, `/users/[username]`; E2E social dedicato.
- **v0.5:** sorgenti ranking `friends` (media semplice dei voti visibili degli amici) e `community` (media semplice con consenso esplicito e soglia 5 contribuenti, gate `feature_flags.community_enabled`), dettaglio voti amici e community nella scheda anime, confronto voti tra utenti con affinità illustrativa (≥5 titoli comuni), segnalazioni di recensioni con moderazione in Django Admin e recensioni nascoste dalla moderazione; test di concorrenza su richieste amicizia opposte e riscatto invito; E2E social esteso.
- **v1.0 (consolidamento):** dashboard Django Admin con conteggi piattaforma, stato DB, provider/gate, stato community e ultimi esiti backup/restore-check; registro `OpsStatusEvent` e comando `record_ops_status` (solo metadati); documentazione operativa aggiornata; verifica finale completa backend (SQLite + PostgreSQL reale), frontend (lint/typecheck/drift/build), E2E Playwright e CI GitHub Actions.

**Aperto / da completare:**

- **Provider esterno (ADR-0006):** gate aperto, nessuna fonte esterna autorizzata integrata. `FakeProvider` è bloccato in produzione; voti/ranking esterni esistono solo da snapshot nel DB o dati di test. CAT-01/CAT-03 e RANK-03 restano quindi coperti dal fallback manuale, non da un provider reale.
- **CI GitHub Actions:** workflow verificato sul remoto: tutti i job (repository tests, backend PostgreSQL reale + concorrenza, frontend lint/typecheck/drift/build, E2E Playwright, build immagini Docker + Compose config) sono verdi sull'ultimo push della v0.5; restano solo avvisi non bloccanti di deprecazione Node 20 per action di terze parti.
- **Ambiente di produzione:** lo stack Compose è stato avviato con successo in locale (incluso login browser via Caddy e backup/restore reale); restano da provare dominio pubblico con certificato ACME, persistenza volumi tra riavvii, chiave `gpg` e procedure di recovery su host reale.
- **Accessibilità:** axe (WCAG A/AA) e focus da tastiera verdi sulle schermate principali; non sono stati eseguiti test con screen reader reali né ridimensionamento al 200%.
- **Fuori perimetro v0.1:** valutazioni secondarie, tag personali, recensioni, ranking manuali, filtri salvati, import/export CSV, amicizie/community, registrazione pubblica e ranking bayesiano non sono attivati.
