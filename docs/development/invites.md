# Inviti e registrazione su invito (v0.4)

Implementazione di `plan.md` §3.3 (modalità `INVITE_ONLY`, inviti monouso con scadenza/revoca/verifica server-side).

## Modello `Invite` (`invites`)

- `created_by` (FK utente, `SET_NULL`), `token_hash` (SHA-256 del token, univoco; **il token in chiaro non è mai memorizzato né loggato**), `email_binding` opzionale, `expires_at`, `redeemed_by`/`redeemed_at`, `revoked_at`, `created_at`.
- Stato derivato: `ACTIVE`, `REDEEMED`, `REVOKED`, `EXPIRED` (scadenza valutata server-side a ogni richiesta).
- Nessun dato del token compare in Django Admin (campo `token_hash` escluso; inviti in sola lettura con azione di revoca via service; niente aggiunta/modifica/eliminazione).

## Service (`apps/social/services.py`)

- **Permesso:** creazione/lista/revoca richiedono utente attivo con permesso nativo Django `social.add_invite` (Super Admin o gruppo `Admin`, a cui il post_migrate assegna `view_invite`/`add_invite`/`change_invite`); altrimenti 403 `FORBIDDEN`.
- **Creazione:** `email` opzionale validata, `expiresInDays` intero 1–90 (default 7); token `secrets.token_urlsafe(32)` restituito **una sola volta** nella risposta di creazione; evento audit `INVITE_CREATED`.
- **Revoca:** transazione con lock; impossibile su invito già riscattato (400); idempotente su invito già revocato; audit `INVITE_REVOKED` una sola volta.
- **Riscatto atomico:** consentito solo con `AppSetting.registration_mode == INVITE_ONLY` (altrimenti 403 `FORBIDDEN`; `PRIVATE` e `PUBLIC` non lo abilitano); lock sull'invito per hash; rifiuta con messaggio neutro `Invito non valido o scaduto.` token inesistente/revocato/riscattato/scaduto o email non corrispondente al binding. Crea utente attivo ordinario (mai staff/superuser), valida username/email con `full_clean` e password con i validatori Django, crea `EmailAddress` verificato primario, marca l'invito `REDEEMED` e registra `INVITE_REDEEMED`; errori di validazione username/email/password → 400 e l'invito resta utilizzabile (rollback transazionale). Consumo singolo garantito dal lock + `redeemed_at`.
- **Throttle:** endpoint di riscatto con contatore DB-backed scope `invite` (default 30/ora per IP/utente, configurabile in `RATE_LIMIT_RATES`); risposta 429 con `Retry-After` ed envelope `RATE_LIMITED`.

## API

| Metodo e percorso | Accesso | Descrizione |
| --- | --- | --- |
| `POST /api/v1/invites` | Sessione + `social.add_invite` | Crea invito `{email?, expiresInDays?}` → 201 `{id, token, emailBinding, expiresAt, createdAt}` (token in chiaro solo qui). |
| `GET /api/v1/invites` | Sessione + `social.add_invite` | Elenco inviti con stato e metadati, **senza** token/hash. |
| `POST /api/v1/invites/{id}/revoke` | Sessione + `social.add_invite` | Revoca invito non riscattato. |
| `POST /api/v1/invites/redeem` | Pubblico + CSRF | Riscatta `{token, username, email, password, displayName?}` → 201 `{detail, username, userId}`. Endpoint pubblico: la protezione CSRF è applicata esplicitamente nel view (token mancante/errato → 403 `CSRF_FAILED`). |

`GET /api/v1/me` espone `canInvite` (vero per Super Admin o utenti con `social.add_invite`) per la UI. La registrazione pubblica `django-allauth` resta disabilitata (`ACCOUNT_SIGNUP_ENABLED=False`).

## UI

Implementate: pagina `/register` (riscatto invito con token precompilato da `?invite=<token>`, username, email, password, nome visualizzato, messaggio di successo e link al login) e sezione «Inviti» in `/community` per chi ha `canInvite` (creazione con email binding/scadenza, token mostrato una sola volta in campo readonly, elenco con stato e Revoca). Dettagli e test E2E in [`community-privacy.md`](community-privacy.md).

## Test

`backend/tests/test_invites.py`: permessi (anonimo/utente ordinario/Admin nativo/Super Admin), hash e non esposizione token, lista, revoca idempotente/riscattato, audit, CSRF su creazione e riscatto, modalità PRIVATE/PUBLIC/INVITE_ONLY, riscatto end-to-end con login del nuovo utente, token monouso, email binding case-insensitive, invito scaduto/revocato/token errato con messaggio neutro, duplicati/weak password con rollback e invito riutilizzabile, campi extra vietati, rate limit 429 con `Retry-After`.
