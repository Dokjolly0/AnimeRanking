# ADR-0002 — Autenticazione, sessioni, MFA e logout

- **Stato:** Accettata
- **Data:** 2026-12-19
- **Decisione collegata:** §3.5, §12.1, §16 di [`plan.md`](../../plan.md)
- **Esito verifica M0:** `django-allauth` 65.23.2, client browser headless montato sotto `/api/v1/auth/browser/v1/`; flusso login → 2FA → sessione DB, logout corrente/globale e protezione Django Admin verificati con test automatici. Per la v0.1 `MFA_REAUTHENTICATION_REQUIRED = False` limita l'attivazione TOTP al solo flusso già autenticato (da rivalutare quando ci sarà una UI di reautenticazione completa).

## Contesto

Django è l'unico proprietario di identità e sessioni. La UI Next.js non implementa autenticazione. Servono sessioni revocabili, protezione CSRF, MFA per gli amministratori e una distinzione non ambigua tra logout dal dispositivo corrente e logout da tutti i dispositivi.

Il login nativo di Django Admin non passa da tutte le protezioni di `django-allauth`: senza interventi, un account staff potrebbe raggiungere `/admin/` aggirando il flusso MFA.

## Opzioni considerate

- **Auth.js/next-auth nel frontend** — scartata: duplicherebbe il proprietario dell'identità e complicherebbe la revoca lato Django.
- **Token JWT in localStorage** — scartata: XSS li espone e la revoca immediata non è garantita.
- **Django + `django-allauth` con sessioni DB e cookie same-origin** — scelta.

## Decisione

1. **Stack:** Django + `django-allauth`, verificando in M0 la modalità headless/API della versione corrente per login, logout, reset password, verifica email, MFA/TOTP ed eventuale OIDC. Gli endpoint vivono sotto `/api/v1/auth/` e sono documentati da OpenAPI; eventuali endpoint Ninja incapsulano service di `allauth` e non duplicano l'autenticazione.
2. **Sessioni:** sessioni Django su database (`SESSION_ENGINE` DB), revocabili server-side; cookie `Secure`, `HttpOnly`, `SameSite=Lax`, path `/`, prefisso `__Host-` in produzione. Nessun token di sessione in localStorage.
3. **CSRF:** protezione nativa Django su ogni richiesta non sicura; il frontend legge il cookie CSRF non HttpOnly e invia `X-CSRFToken`; `CSRF_TRUSTED_ORIGINS` contiene solo `APP_BASE_URL`.
4. **MFA:** TOTP obbligatoria in produzione per il Super Admin e per qualunque utente acceda a Django Admin, con codici di recupero hashati.
5. **Django Admin:** `/admin/login/` è disabilitato o rediretto al flusso `allauth`; un custom `AdminSite`/middleware richiede sessione `allauth` + MFA verificata prima di consentire qualunque pagina admin. Nessun bypass del form nativo; test T30.
6. **Logout:**
   - `POST /api/v1/auth/logout` revoca **solo la sessione corrente**; le altre restano attive.
   - `POST /api/v1/auth/logout-all` revoca **tutte le sessioni** dell'utente; in Impostazioni è un'azione distinta con conferma.
   - Sospensione, disattivazione, cambio permessi/ruolo, reset/cambio password e revoca amministrativa revocano tutte le sessioni; il vecchio cookie riceve 401. La riattivazione non ripristina sessioni precedenti.
7. **Password e recupero:** Argon2 tramite Django (libreria mantenuta), policy ragionevole, messaggi neutri; recupero solo con email configurata e verificata, altrimenti flusso amministrativo documentato.
8. **Rate limiting:** `django-axes` e throttle Django Ninja su PostgreSQL (vedi ADR-0005).

## Conseguenze

- Il frontend non decide mai se un utente è autenticato o autorizzato: mostra solo lo stato restituito dall'API.
- La modalità headless di `django-allauth` e l'integrazione MFA vanno verificate con uno spike in M0; se la versione scelta non coprisse MFA, si integra una libreria mantenuta (es. `django-otp`) prima del rilascio.
- Richiede `AUTHENTICATION_BACKENDS` coerenti con `django-allauth` e test end-to-end dal frontend Next.

## Verifica

- Test T26 (CSRF), T27 (logout sessione corrente), T29 (logout-all ed eventi di sicurezza), T30 (accesso a Django Admin senza MFA respinto).
- Test end-to-end da Next.js: login → sessione → CSRF → MFA → logout.
