# ADR-0005 — Rate limiting con contatori su PostgreSQL

- **Stato:** Accettata
- **Data:** 2026-12-19
- **Decisione collegata:** §3.5, §17.1 di [`plan.md`](../../plan.md)
- **Esito implementazione:** `django-axes` sul login (5 fallimenti / 15 minuti per username+IP, lockout 429 JSON con `Retry-After`) e throttle Django Ninja persistito su PostgreSQL (`rate_limit_counters`) per mutazioni (120/min per utente) ed export (10/ora). Test e comandi di cleanup in `backend/tests/test_rate_limiting.py`.

## Contesto

Login, reset password, inviti e operazioni sensibili devono essere protetti da abusi e brute force. La v0.1 gira su Docker Compose con un numero ridotto di utenti e senza Redis o worker dedicati. I contatori in memoria non sono condivisi tra processi/restart; il database è già condiviso tra i worker API e sufficiente per la scala iniziale.

## Opzioni considerate

- **Redis + middleware dedicato** — più performante su larga scala, ma aggiunge un servizio e complessità operativa non giustificata in v0.1.
- **Solo rate limit in memoria/cache LocMem** — non condiviso tra processi/restart, inadatto.
- **`django-axes` + throttle Django Ninja con contatori in PostgreSQL** — scelta.

## Decisione

1. **Login / brute force (`django-axes`):** `AxesStandaloneBackend` è il primo backend di autenticazione, `AxesMiddleware` è attivo. Parametri: `AXES_FAILURE_LIMIT = 5`, `AXES_COOLOFF_TIME = 15 minuti`, `AXES_LOCKOUT_PARAMETERS = [["username", "ip_address"]]` (coppia username+IP: un attaccante non blocca altri utenti dallo stesso IP né lo stesso username da altri IP), `AXES_RESET_ON_SUCCESS = True`. Il sesto tentativo durante il lockout riceve `429` JSON con envelope `RATE_LIMITED`, `details.retryAfter`, header `Retry-After` e `Cache-Control: no-store` tramite `apps.accounts.lockout.lockout_response`.
2. **Rate limit applicativo (Django Ninja + PostgreSQL):** `apps.accounts.throttling.DatabaseRateThrottle` usa la tabella `rate_limit_counters` (`scope`, `subject`, `window_start`, `count`; UQ `(scope, subject, window_start)`, indice `window_start`). Finestra fissa; `select_for_update` in transazione; soggetto `user:<id>` se autenticato, altrimenti `ip:<client>`; in caso di `IntegrityError` da corsa su nuova finestra ritenta.
3. **Soglie (`settings.RATE_LIMIT_RATES`):**
   - `user`: `120/min` — solo metodi mutanti (`POST`, `PUT`, `PATCH`, `DELETE`) su tutte le API Ninja; i metodi safe non consumano il contatore. Le richieste anonime mutanti sono conteggiate per IP.
   - `export`: `10/hour` — applicata all'endpoint `GET /api/v1/me/export` (throttle dedicato).
   - `django-allauth` mantiene i propri limiti integrati (es. login `30/m/ip`, reset password `20/m/ip,5/m/key`) attivi in produzione; nei test unitari sono disattivati in `config/settings/test.py` perché la suite esegue molti login ravvicinati, mentre axes e throttle DB sono coperti da test dedicati.
4. **Limite superato:** `429` con envelope comune `{"error": {"code": "RATE_LIMITED", "message": "...", "requestId": "...", ...}}` e header `Retry-After` (secondi) calcolato dalla fine della finestra o dal cooloff axes.
5. **Pulizia:** management command `cleanup_rate_limits` (default retention 24 ore, `--retention-hours` configurabile) e `cleanup_idempotency_keys` per le chiavi scadute; lanciabili da cron dell'host, nessun worker dedicato.

## Conseguenze

- Nessun nuovo servizio da mantenere in v0.1; il costo è qualche query in più sulle richieste protette.
- I limiti sono condivisi tra i processi API perché persistiti su PostgreSQL e sopravvivono ai restart.
- Se in futuro il carico o il multi-istanza lo richiederanno, Redis sarà valutato con un nuovo ADR.

## Verifica

- Test login: 5 password errate respinte, sesto tentativo (anche con password corretta) → `429` con `Retry-After`, envelope `RATE_LIMITED`, `no-store`, nessuna sessione; un altro username dallo stesso IP accede regolarmente.
- Test API: con `RATE_LIMIT_RATES={"user": "2/min"}` due mutazioni consentite, terza → `429 RATE_LIMITED` con `Retry-After`; contatore DB `user:<id>` = 2; `GET` restano consentiti; altro utente non bloccato.
- Test export: con `export=1/hour` il secondo export → `429`; `GET /me` resta disponibile; altro utente può esportare.
- Test cleanup: rimozione solo di chiavi idempotenti scadute e bucket oltre retention; `parse_rate` valida i formati supportati.
