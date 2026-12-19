# Test end-to-end Playwright (E2E)

Suite browser reale (`frontend/e2e/tracker-flow.spec.ts`) che avvia insieme backend Django e frontend Next.js, senza Docker. Usa Chromium di Playwright (`@playwright/test` 1.66.1).

## Comando

```powershell
cd frontend
pnpm exec playwright install chromium   # una tantum (scarica il browser)
pnpm test:e2e
```

Playwright avvia automaticamente due `webServer` (vedi `frontend/playwright.config.ts`):

1. **Backend:** `scripts/e2e/start_backend.py` eseguito con il Python del venv `backend/.venv` (override con `BACKEND_PYTHON`); imposta `DJANGO_SETTINGS_MODULE=config.settings.e2e` ed `E2E_DB_PATH` (default `backend/e2e.sqlite3`), ricrea il database SQLite E2E, esegue `migrate`, `seed_e2e` e `runserver 127.0.0.1:8000 --noreload`. Health check: `GET /api/v1/health/live`.
2. **Frontend:** `pnpm dev` su `http://localhost:3000` con `INTERNAL_API_URL=http://127.0.0.1:8000`; il rewrite `/api/*` di Next inoltra a Django. `reuseExistingServer: false` per garantire dati puliti.

`config/settings/e2e.py` eredita da `local.py` con: SQLite dedicato in modalità **WAL** con `busy_timeout=30000` e `timeout=30` (il dev server Django è multi-thread e il frontend invia richieste concorrenti; senza WAL può comparire intermittentemente `database is locked`), `PASSWORD_HASHERS` veloce (MD5), `ACCOUNT_RATE_LIMITS=False`, `RATE_LIMITS_RATES` alti, `CACHES` dummy (per riutilizzare lo stesso codice TOTP dopo l'attivazione nella stessa run), `CSRF_TRUSTED_ORIGINS` per `localhost:3000`/`127.0.0.1:3000`, `REGISTRATION_MODE` E2E impostato a `INVITE_ONLY` da `seed_e2e`. Docker/PostgreSQL non sono necessari per gli E2E. La suite comprende `accessibility.spec.ts`, `social-flow.spec.ts` (v0.4/v0.5: inviti, registrazione, amicizie, privacy, voti amici, segnalazione, confronto, blocco), `tracker-flow.spec.ts` (flusso owner completo + mobile 360 px).

## Dati seed (`manage.py seed_e2e`)

Il comando (`apps/ops/management/commands/seed_e2e.py`) **rifiuta** di girare se `DJANGO_SETTINGS_MODULE` non contiene `e2e`. Crea:

- `e2e_owner` / `E2E-Owner-Password-2026!` — Super Admin con email verificata (per bootstrap-like login e MFA);
- `e2e_viewer` / `E2E-Viewer-Password-2026!` — utente ordinario con email verificata;
- catalogo locale con 3 fixture: **Romance E2E Uno** (TV 2022, 12 ep., romance+comedy, voto esterno fake 8.50 su 500 voti), **Romance E2E Due** (TV 2023, 11 ep., romance+drama, 9.00 su 120 voti), **Azione E2E** (film 2021, action, 7.00 su 30 voti), con `AnimeExternalRef` provider `fake` e `ExternalRating` normalizzati.

Il DB E2E è ricreato a ogni esecuzione; nessun dato reale o segreto di produzione è coinvolto.

## Cosa copre la suite

### Test 1 — flusso completo proprietario (`Desktop Chrome`)

1. **Guardia sessione:** `/library` senza login → `/login?next=%2Flibrary`; credenziali errate → alert "Credenziali non valide" e nessun accesso.
2. **Login** proprietario (senza MFA) → Dashboard, "0 titoli in libreria".
3. **Esplora:** ricerca "Romance E2E" → 2 risultati; visibile il pulsante "Aggiungi anime mancante" (proprietario).
4. **Scheda anime:** dettaglio, titolo originale, voto esterno 8.5 con fonte `fake`; "Aggiungi alla watchlist" (PLANNING, versione 1); cambio stato in WATCHING (versione 2); `+1 episodio` due volte (`2/12`); voto `9,5` → "Voto attuale: 9,5"; aggiunta preferiti; nota "Nota E2E"; date inizio/fine; messaggi di stato verificati.
5. **Dashboard:** 1 titolo in libreria, `2/12` in visione; `+1 episodio` dalla dashboard → `3/12`.
6. **Le mie liste:** card con titolo, `3/12`, voto 9,5, "★ Preferito", "Nota E2E"; filtro stato COMPLETED → stato vuoto con filtri; "Azzera filtri" → il titolo riappare.
7. **Ranking:** personale (`my-rated-anime`, posizione e voto 9,5); cambio sorgente in esterna → `external-snapshots:local-catalog`, voto 8,5, "Fonte: fake".
8. **Impostazioni:** profilo `e2e_owner` / Super Admin; attivazione MFA TOTP (legge il segreto dalla pagina, genera il codice TOTP a 6 cifre con HMAC-SHA1, conferma → "MFA attiva su questo account."); download export JSON (`animerank-export.json`) verificato con `schemaVersion: 1`, utente proprietario, 1 entry con stato WATCHING, progresso 3, voto 9.5, preferito, nota e date; "Esci da tutti i dispositivi" con conferma → `/login`; `/library` → di nuovo `/login?next=%2Flibrary`.
9. **Nuovo login con MFA obbligatoria:** password → "Verifica in due passaggi", codice TOTP → redirect a `/library` (rispetta `next`), titolo visibile.

### Test 2 — utente ordinario e layout mobile 360×800

Login `e2e_viewer`; verifica che il pulsante "Aggiungi anime mancante" **non** esista in Esplora; navigazione Dashboard → Esplora (con ricerca) → Le mie liste (stato vuoto) → Ranking → Impostazioni; su ogni schermata verifica `document.documentElement.scrollWidth - window.innerWidth <= 1` (nessun overflow orizzontale a 360 px) e che il nome utente del profilo sia visibile in Impostazioni (dopo il fix `min-w-0` sui grid item e `max-w-full` sul segreto TOTP). Questo test ha già rilevato e fatto correggere un overflow di 27 px in Impostazioni su mobile.

### Test 3 — accessibilità (`e2e/accessibility.spec.ts`)

Con `@axe-core/playwright` (tag `wcag2a`, `wcag2aa`, `wcag21a`, `wcag21aa`, `wcag22aa`) analizza con axe le schermate **login, Dashboard, Esplora (vuota e con risultati), dettaglio anime, Le mie liste, Ranking, Impostazioni** e richiede **zero violazioni**. Verifica inoltre la **navigazione da tastiera**: dopo il login, con `Tab` il focus attraversa i primi elementi interattivi (incluso il link `AnimeRank`), ognuno con outline/box-shadow di focus visibile. Il portal del dev tools di Next in sviluppo (`nextjs-portal`) viene ignorato nel conteggio del focus.

## Configurazione e artefatti

- `frontend/playwright.config.ts`: `workers: 1` (DB condiviso), `fullyParallel: false`, `retries: 0`, timeout test 120s, expect 15s, `baseURL http://localhost:3000`, trace/screenshot/video solo su failure, reporter `list` + HTML in `frontend/playwright-report/` (ignorata da git), artefatti in `frontend/test-results/` (ignorata da git).
- **Stabilità CI:** i retry sono disabilitati perché il backend E2E viene seminato una sola volta per `webServer`: un secondo tentativo ripartirebbe su dati già modificati dal primo (falso fallimento). Il codice TOTP viene generato solo dopo l'inizio di una nuova finestra di 30 s se mancano meno di 15 s alla scadenza (`freshTotp`), garantendo validità residua sufficiente a hydration, fill, click e latenza CI. La causa reale dei fallimenti CI era una corsa sul segreto TOTP: `fetchTotpSetup()` veniva invocato due volte in parallelo dal doppio effetto di React StrictMode in sviluppo; ogni GET di setup allauth rigenera il segreto in sessione, quindi la pagina poteva mostrare il segreto della prima risposta mentre la sessione conservava quello della seconda. `fetchTotpSetup()` ora condivide la promise in-flight tra chiamate concorrenti (un solo GET), eliminando la corsa.
- I test usano il client con CSRF reale del browser (cookie same-origin via rewrite Next), non mock: esercitano autenticazione, MFA, persistenza SQLite, transazioni/versionamento, ranking e download export.

## Risultato verificato

```
Running 3 tests using 1 worker
ok 1 ... schermate principali senza violazioni axe e navigazione da tastiera con focus visibile
ok 2 ... flusso completo owner ... (Desktop Chrome)
ok 3 ... utente ordinario e layout mobile 360px ...
3 passed
```

## Accessibilità verificata

- Axe (WCAG 2.0/2.1/2.2 A+AA): nessuna violazione sulle schermate principali elencate nel Test 3.
- Focus da tastiera visibile su link di navigazione, logo e controlli (outline `accent-strong` via `focus-visible`).
- Layout mobile 360 px senza overflow orizzontale (Test 2); il test E2E aveva già fatto correggere un overflow di 27 px in Impostazioni.
- Limiti: non sono eseguiti test automatici di contrasto con strumenti diversi da axe, ridimensionamento al 200% o screen reader reali; il focus trap dei dialoghi non è applicabile perché non sono presenti modali (la conferma logout-all è inline).

## Limiti e note

- Gli E2E girano su SQLite (non PostgreSQL) e con `DummyCache`/rate limit alti: la verifica di concorrenza e PostgreSQL reale resta demandata ai test di integrazione/CI con servizio Postgres (vedi `backend/config/settings/test.py` e il task CI).
- Next.js in `dev` può stampare avvisi non bloccanti sull'instant navigation validation dei segmenti client (`cacheComponents`): non influiscono sui test né sulla build di produzione.
- Playwright in CI richiede `pnpm exec playwright install --with-deps chromium` (Linux) prima di `pnpm test:e2e`.
