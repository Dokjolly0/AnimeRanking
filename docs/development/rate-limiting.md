# Rate limiting e lockout (v0.1)

Implementazione di ADR-0005. Due livelli attivi in produzione, senza Redis né worker dedicati:

1. **Login / brute force — `django-axes` su database**
   - `AxesStandaloneBackend` è il primo backend in `AUTHENTICATION_BACKENDS`; `AxesMiddleware` è in coda ai middleware.
   - Parametri (`config/settings/base.py`): `AXES_FAILURE_LIMIT = 5`, `AXES_COOLOFF_TIME = timedelta(minutes=15)`, `AXES_LOCKOUT_PARAMETERS = [["username", "ip_address"]]`, `AXES_RESET_ON_SUCCESS = True`, `AXES_HTTP_RESPONSE_CODE = 429`, `AXES_LOCKOUT_CALLABLE = "apps.accounts.lockout.lockout_response"`.
   - Dopo 5 tentativi falliti con la stessa coppia username+IP, i tentativi successivi nel periodo di cooloff (anche con password corretta) ricevono `429` senza creare sessione. La risposta JSON:

     ```json
     {
       "error": {
         "code": "RATE_LIMITED",
         "message": "Troppi tentativi di accesso. Riprova più tardi.",
         "requestId": "<hex>",
         "details": { "retryAfter": 900 }
       }
     }
     ```
     Header: `Retry-After: 900` (secondi di cooloff) e `Cache-Control: no-store`.
   - Il lockout è per coppia username+IP: un altro utente dallo stesso IP non è bloccato; lo stesso username da un altro IP segue la propria soglia.

2. **Throttle API — `DatabaseRateThrottle` (`apps/accounts/throttling.py`)**
   - Contatori fixed-window nella tabella `rate_limit_counters` (`scope`, `subject`, `window_start`, `count`; UQ `(scope, subject, window_start)`, indice `window_start`). In transazione con `select_for_update`; soggetto `user:<id>` per utenti autenticati, `ip:<client>` per anonimi (IP da `X-Forwarded-For` ultimo valore o `REMOTE_ADDR`).
   - Soglie (`RATE_LIMIT_RATES` in `config/settings/base.py`, sovrascrivibili in test con `override_settings`):
     - `user`: `120/min` — solo metodi mutanti (`POST`, `PUT`, `PATCH`, `DELETE`) via throttle di default di `NinjaAPI`; i `GET` non consumano il contatore.
     - `export`: `10/hour` — throttle dedicato su `GET /api/v1/me/export`.
   - Limite superato: `429` con envelope comune `{"error": {"code": "RATE_LIMITED", "message": "...", "requestId": "..."}}` e header `Retry-After` calcolato fino alla fine della finestra (via `wait()` di Ninja).
   - `parse_rate("120/min")` supporta `/s`, `/sec`, `/second`, `/m`, `/min`, `/minute`, `/h`, `/hour`, `/d`, `/day`; formati non validi → `ValueError`.

3. **Limiti integrati di `django-allauth`** (attivi in produzione, `ACCOUNT_RATE_LIMITS` default): login `30/m/ip`, reset password `20/m/ip,5/m/key`, signup `20/m/ip` (chiuso), ecc. In `config/settings/test.py` `ACCOUNT_RATE_LIMITS = False` perché la suite esegue molti login in pochi secondi dallo stesso IP di test; i test di rate limiting coprono axes e throttle DB. `RATE_LIMIT_RATES` nei test è molto alto salvo override nei test dedicati.

## Pulizia (cron dell'host, nessun worker)

- `python manage.py cleanup_rate_limits [--retention-hours 24]` — elimina i bucket `window_start` più vecchi della retention (default 24 ore).
- `python manage.py cleanup_idempotency_keys` — elimina le chiavi `IdempotencyKey` con `expires_at <= now` (retention 24 ore dalla creazione; vedi `library.md`).

Entrambi i comandi sono idempotenti e sicuri da eseguire periodicamente da cron.

## Test (`backend/tests/test_rate_limiting.py`)

- `parse_rate`: periodi validi e formati non validi.
- Lockout login: 5 password errate → tentativi respinti e nessuna sessione; sesto tentativo (anche con password corretta) → `429` con `Retry-After`, `no-store`, envelope `RATE_LIMITED` e `details.retryAfter`; `GET /me` resta `401`; un altro username dallo stesso IP accede.
- Throttle mutazioni (con `RATE_LIMIT_RATES={"user": "2/min"}`): due `PUT` consentiti (201/200), terzo → `429 RATE_LIMITED` con `Retry-After`; contatore DB `user:<id>` = 2 (non incrementato dal tentativo rifiutato); `GET /library` e `GET /dashboard` restano `200`; un altro utente non è bloccato e ha il proprio contatore.
- Export (con `export=1/hour`): primo export `200`, secondo `429`; `GET /me` resta `200`; un altro utente può esportare.
- Cleanup: chiavi idempotenti scadute vs vive; bucket rate limit vecchi vs recenti; `--retention-hours 1`.
