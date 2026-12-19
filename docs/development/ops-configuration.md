# Configurazione piattaforma e registro audit (v0.4)

Fondamenta amministrative per `plan.md` §12.1, §15.1, §17.1.

## `AppSetting` (`app_settings`)

- Singleton (`pk=1`): `registration_mode` (`PRIVATE` default, `INVITE_ONLY`, `PUBLIC`), `provider_name` (default `manual`), `feature_flags` (oggetto JSON), `updated_at`, `updated_by`. Seminato dalla migrazione `ops.0001_initial`; `get_app_settings()` lo crea dai default d'ambiente (`REGISTRATION_MODE`, `CATALOG_PROVIDER`) se assente.
- Modifiche solo via `update_app_settings(actor, ...)` transazionale con lock: richiede Super Admin attivo (`is_superuser`), valida i campi (modalità in enum, `providerName` non vuoto max 50, `featureFlags` oggetto con chiavi stringa max 100), non scrive nulla se i valori non cambiano, aggiorna `updated_by` e registra `APP_SETTINGS_UPDATED` in audit. Errori → `OpsPermissionError`/`OpsError`.
- Django Admin (`/admin/`): modello registrato sul custom AdminSite (quindi richiede sessione+MFA); nessuna aggiunta/eliminazione; modifica solo Super Admin; il salvataggio passa dal service (che scrive l'audit). Campi visibili: modalità, provider, feature flags, data/autore ultimo aggiornamento. In v0.4 `INVITE_ONLY` abilita il riscatto inviti; `PUBLIC` è memorizzabile come configurazione ma la registrazione pubblica resta disabilitata in `django-allauth` (`ACCOUNT_SIGNUP_ENABLED=False`) finché non sarà introdotta dopo la v1.0.

## `AuditLog` (`audit_logs`)

- Campi: `actor` (FK utente, `SET_NULL`), `action`, `target_type`, `target_id`, `outcome` (`SUCCESS`/`DENIED`/`FAILURE`), `request_id`, `created_at`; indice `(action, created_at)`.
- **Append-only applicativo:** `save()` su righe esistenti, `delete()` e `QuerySet.update()/delete()` sollevano `TypeError`; nessuna modifica/eliminazione dall'Admin (solo visualizzazione, riservata al Super Admin; i moderatori avranno filtri dedicati in v0.5). Nessun segreto, nota, token, corpo o dato personale viene salvato: solo azione, tipo/ID risorsa ed esito.
- `log_audit(actor, action, target_type, target_id, outcome, request_id)` normalizza attore anonimo/eliminato a `None`, tronca i campi e degrada un outcome ignoto a `FAILURE`.
- Hook attivi: `BOOTSTRAP_ADMIN_CREATED` (bootstrap), `USER_SUSPENDED`/`USER_REACTIVATED`/`USER_ACCESS_UPDATED`/`USER_DELETED` (service account), `MANUAL_ANIME_CREATED` (catalogo manuale), `APP_SETTINGS_UPDATED`, `INVITE_CREATED`/`INVITE_REVOKED`/`INVITE_REDEEMED`, `FRIEND_REQUEST_SENT`/`FRIEND_REQUEST_ACCEPTED`/`FRIEND_REQUEST_REJECTED`/`FRIEND_REQUEST_CANCELLED`/`FRIEND_REMOVED`, `USER_BLOCKED`/`USER_UNBLOCKED`, `REPORT_CREATED`/`REPORT_DISMISSED`/`REPORT_ACTION_TAKEN`.
- **Gate community interna:** `feature_flags["community_enabled"]` (default assente/false) abilita `source=community` e l'aggregato `GET /api/v1/anime/{id}/community-rating`; può essere attivato solo dal Super Admin tramite il service/Admin. La moderazione delle segnalazioni (`ContentReport`) è in Django Admin con azioni che passano da `apps.social.reports.moderate_report` e richiede il permesso nativo `social.change_contentreport` (assegnato al gruppo `Admin`).

## Testi e verifiche

`backend/tests/test_ops_audit.py`: append-only su istanza e queryset, sanitizzazione attore/outcome, singleton e default, autorizzazione Super Admin, validazione modalità/provider/feature flags, audit solo su modifica effettiva, hook di audit su catalogo e servizi account senza contenuti sensibili. `manage.py check` e `makemigrations --check` coprono migrazione e registrazione Admin.
