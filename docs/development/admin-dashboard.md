# Dashboard Django Admin e stato operativo (v1.0)

Consolidamento di `plan.md` §12.1 per il pannello amministrativo (`/admin/`, sempre dietro sessione + MFA).

## Dashboard

`AnimeRankAdminSite.index` (in `apps/accounts/admin_site.py`) arricchisce il contesto dell'indice con soli **conteggi e metadati**, senza contenuti personali, e usa il template `apps/accounts/templates/admin/animerank_index.html` (estende `admin/index.html`, mantiene l'elenco app):

- account attivi e account sospesi (`status=SUSPENDED`);
- titoli nel catalogo locale;
- stato database (`SELECT 1` → «operativo» / «non disponibile», nessun dettaglio interno);
- provider dati configurato + nota esplicita «Gate provider esterno: aperto / integrazione esterna non attiva»;
- modalità di registrazione e stato del gate community interna (`community_enabled`);
- ultimo backup e ultima prova di restore registrati (data/ora, esito, nota breve; oppure «Nessun … registrato»);
- numero di eventi audit con esito `FAILURE` e nota «Errori integrazione provider: nessuno (provider non configurato)».

Nessun titolo/nota/utente viene mostrato nella dashboard: i conteggi non espongono dati privati. Le viste Admin di `AuditLog` e `OpsStatusEvent` restano in sola lettura (Super Admin); inviti e segnalazioni sono gestiti con azioni che passano dai service e scrivono audit.

## Registro stato operativo (`OpsStatusEvent`)

- Modello `apps.ops.OpsStatusEvent` (`ops_status_events`): `kind` (`BACKUP`/`RESTORE_CHECK`), `outcome` (`SUCCESS`/`FAILURE`), `occurred_at`, `note` (max 255, senza segreti/contenuti), `created_at`.
- Comando (da eseguire dopo aver lanciato gli script di backup/restore-check, ad esempio via cron dell'host):

```powershell
docker compose exec api python manage.py record_ops_status --kind backup --outcome success --note "dump giornaliero cifrato age"
docker compose exec api python manage.py record_ops_status --kind restore-check --outcome success --note "report 2026-12-19 ok" --occurred-at 2026-12-19T04:00:00Z
```

Valida `kind`/`outcome`, nota ≤ 255 caratteri e timestamp ISO 8601 (naive convertito nella timezone corrente); nessun contenuto del dump o credenziale viene salvato. In Django Admin `/admin/ops/opsstatusevent/` è visibile in sola lettura al Super Admin.

## Test

`backend/tests/test_ops_audit.py::test_ops_status_command_and_admin_dashboard`: registrazione eventi backup/restore via comando (inclusi errori di validazione), accesso reale a `/admin/` con Super Admin + TOTP e verifica del contenuto della dashboard (conteggi, stato DB, provider/gate, community non attiva, ultime note backup/restore), assenza di titoli del catalogo nella dashboard, viste Admin audit/eventi in sola lettura.
