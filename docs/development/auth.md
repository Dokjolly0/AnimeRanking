# Autenticazione, sessioni, MFA e logout

Implementazione della v0.1 basata su **Django + `django-allauth`** (client headless `browser`), sessioni su database, CSRF nativo e MFA TOTP. Riferimenti: ADR-0002, `plan.md` §3.5.

## Proprietà e principi

- Django è l'unico proprietario di identità, credenziali, sessioni, MFA, reset e logout. Next.js non usa Auth.js, non salva token in localStorage e mostra solo lo stato restituito dall'API.
- Cookie di sessione DB (`sessionid` in sviluppo; `__Host-sessionid` in produzione con `Secure` + `HttpOnly` + `SameSite=Lax`). Nessun JWT nel browser.
- Tutte le mutazioni richiedono il cookie CSRF e l'header `X-CSRFToken`. Il token ruota al login: dopo un login riuscito va riletto il cookie/endpoint CSRF.
- Registrazione pubblica chiusa (`ACCOUNT_SIGNUP_ENABLED = False`): il primo account nasce da `bootstrap_admin`, che crea anche l'`EmailAddress` verificato necessario per abilitare la MFA.

## Endpoint

| Metodo e percorso | Funzione |
|---|---|
| `GET /api/v1/auth/csrf` | Garantisce il cookie CSRF e restituisce `{"csrfToken": "..."}` |
| `POST /api/v1/auth/browser/v1/auth/login` | Login con `{"username": "...", "password": "..."}` |
| `POST /api/v1/auth/browser/v1/auth/2fa/authenticate` | Verifica TOTP/recovery code `{"code": "..."}` quando il login è in attesa di MFA |
| `GET /api/v1/auth/browser/v1/account/authenticators/totp` | Avvia l'iscrizione TOTP: `404` con `meta.secret` e `meta.totp_url` (`otpauth://...`) |
| `POST /api/v1/auth/browser/v1/account/authenticators/totp` | Attiva TOTP confermando `{"code": "..."}` |
| `POST /api/v1/auth/browser/v1/account/authenticators/recovery-codes` | Genera i codici di recupero (gestiti da `allauth.mfa`) |
| `POST /api/v1/auth/logout` | Revoca **solo la sessione corrente** (questo dispositivo) |
| `POST /api/v1/auth/logout-all` | Revoca **tutte le sessioni** dell'utente su tutti i dispositivi |
| `GET /api/v1/me` | Profilo dell'utente autenticato (altrimenti `401`) |

Gli endpoint `allauth` sono montati sotto `/api/v1/auth/` e rispondono con l'envelope di `django-allauth` headless (`status`, `data`, `meta`). `logout` e `logout-all` sono endpoint Django Ninja con `SessionAuth` e CSRF.

## Flusso di login

1. `GET /api/v1/auth/csrf` → cookie `csrftoken` + token per l'header.
2. `POST .../auth/login` con header `X-CSRFToken`:
   - utente senza MFA: `200`, `meta.is_authenticated = true`, cookie di sessione impostato;
   - utente con MFA attiva: `401` con `data.flows` contenente `{"id":"mfa_authenticate","is_pending":true,...}` e nessuna sessione autenticata.
3. In caso di MFA: `POST .../auth/2fa/authenticate` con `{"code": "<TOTP>"}` e nuovo token CSRF → `200` autenticato.
4. `GET /api/v1/me` per profilo e `roleLabel` derivato dai flag nativi Django.

## MFA e Django Admin

- TOTP è obbligatoria in produzione per il Super Admin e per qualunque utente acceda a Django Admin.
- Il form nativo `/admin/login/` è **disabilitato**: GET redirige a `APP_BASE_URL/login` (con `next`), POST risponde `405`. Nessun login nativo può essere usato per aggirare `allauth`.
- `AnimeRankAdminSite.has_permission` richiede, a ogni richiesta: utente autenticato, attivo, `is_staff=True` e MFA attiva (`is_mfa_enabled`). Un account staff autenticato ma senza MFA viene rediretto e non vede l'admin.
- Flusso di iscrizione: dopo il primo login, l'utente chiama `GET .../account/authenticators/totp`, registra il secret nell'app TOTP e conferma con `POST` il codice corrente. Da quel momento ogni nuovo login richiede 2FA. In produzione `MFA_TRUST_ENABLED = False` (nessun trust del browser).
- In v0.1 `MFA_REAUTHENTICATION_REQUIRED = False` per consentire l'attivazione TOTP dal flusso già autenticato senza round-trip email; da rivalutare quando la UI offrirà la reautenticazione completa.

## Logout e revoca

- `POST /api/v1/auth/logout`: chiude solo la sessione corrente; le altre restano attive.
- `POST /api/v1/auth/logout-all`: `apps.accounts.services.revoke_all_sessions(user)` termina tutte le `allauth.usersessions.UserSession` e le eventuali sessioni Django residue dell'utente.
- Eventi di sicurezza: i receiver in `apps/accounts/signals.py` collegati a `password_changed`, `password_set`, `password_reset` revocano tutte le sessioni; `ACCOUNT_LOGOUT_ON_PASSWORD_CHANGE = True`. La riattivazione di un account non ripristina sessioni precedenti.
- `services.revoke_all_sessions` è il punto unico riusato da logout-all, eventi password e future azioni amministrative (sospensione/cambio permessi).

## Configurazione rilevante (`config/settings/base.py`)

`INSTALLED_APPS`: `django.contrib.sites`, `allauth`, `allauth.account`, `allauth.headless`, `allauth.mfa`, `allauth.usersessions`. `SITE_ID = 1`. Middleware: `AccountMiddleware` e `UserSessionsMiddleware` dopo `AuthenticationMiddleware`. `HEADLESS_ONLY = True`, `HEADLESS_CLIENTS = ["browser"]`, `ACCOUNT_LOGIN_METHODS = {"username"}`, `ACCOUNT_SIGNUP_ENABLED = False`, `ACCOUNT_PREVENT_ENUMERATION = True`, `MFA_SUPPORTED_TYPES = ["totp", "recovery_codes"]`, `MFA_TOTP_ISSUER = "AnimeRank"`, `USERSESSIONS_TRACK_ACTIVITY = True`. `SESSION_ENGINE` database.

## Test automatici (`backend/tests/test_auth.py`)

- CSRF endpoint e cookie; `401` su `/api/v1/me` non autenticato; login senza CSRF respinto; sessione DB e cookie HttpOnly; registrazione pubblica chiusa.
- **T26:** mutazione senza CSRF → 403 e nessun effetto.
- **T27:** logout corrente chiude solo il dispositivo corrente; l'altro resta autenticato.
- **T29:** logout-all revoca tutti i dispositivi; evento di cambio password revoca tutte le sessioni.
- **T30:** Django Admin richiede MFA; login nativo disabilitato (`POST` → 405); attivazione TOTP via headless; login successivo con 2FA obbligatorio, codice errato respinto; account staff senza MFA non accede all'admin.
