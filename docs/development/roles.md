# Ruoli, permessi e gestione utenti (v0.1)

Implementazione di ADR-0003: l'autenticazione nativa Django è l'unica fonte di verità, senza colonna `role` né costanti di permesso parallele.

## Modello

- **Super Admin** = utente attivo con `is_superuser=True`, creato da `bootstrap_admin`.
- **Admin** = utente attivo con `is_staff=True` e appartenente al gruppo nativo `Admin`.
- **User** = utente attivo autenticato senza `is_staff`.
- Etichetta derivata per la UI: `User.role_label` (`Super Admin` / `Admin` / `User`); non è un campo salvato.

## Gruppo Admin

- La migration `accounts.0002_admin_group` crea il gruppo `Admin`.
- Il receiver `post_migrate` in `apps/accounts/permissions.py` assegna in modo idempotente i permessi nativi `accounts.view_user` e `accounts.change_user` dopo che Django ha creato i permessi.
- Un Admin non riceve permessi su configurazione, provider, backup, ruoli o contenuti personali altrui. Non può gestire account staff o Super Admin.

## Service (`apps/accounts/services.py`)

Tutte le operazioni sensibili passano da qui, in transazione con lock (`select_for_update`):

| Funzione | Chi può | Effetto |
|---|---|---|
| `suspend_user(user_id, actor)` | Super Admin; Admin sugli utenti ordinari | `status=SUSPENDED`, `is_active=False`, revoca tutte le sessioni; blocca l'ultimo Super Admin attivo |
| `reactivate_user(user_id, actor)` | Super Admin; Admin sugli utenti ordinari | `status=ACTIVE`, `is_active=True`; non ripristina vecchie sessioni |
| `set_user_access(user_id, actor, is_staff, is_superuser, group_names)` | Solo Super Admin | Aggiorna flag/gruppi nativi; se i permessi cambiano revoca tutte le sessioni; blocca la retrocessione dell'ultimo Super Admin; gruppi inesistenti → `ValueError` |
| `delete_user(user_id, actor)` | Solo Super Admin | Revoca sessioni ed elimina; blocca l'ultimo Super Admin attivo |
| `revoke_all_sessions(user)` | Service interno | Termina `UserSession` e sessioni Django residue dell'utente |

Errori: `AccountPermissionError` (sottoclasse di `PermissionError`) per attore non autorizzato/gerarchia; `LastSuperAdminError` quando l'operazione lascerebbe la piattaforma senza Super Admin attivo.

Per l'ultimo Super Admin, prima di modificarlo vengono bloccate in ordine di `pk` le righe degli altri Super Admin attivi, poi la riga target: le decisioni concorrenti sono serializzate. Con almeno due Super Admin attivi la sospensione/retrocessione di uno è consentita.

## Django Admin

- Accesso consentito solo a `is_staff` con MFA attiva (vedi `auth.md`).
- `UserAdmin.get_queryset`: per un Admin non-superuser mostra solo utenti ordinari (`is_staff=False`, `is_superuser=False`); l'accesso diretto via URL a staff/Super Admin non restituisce il form (redirect/403).
- `get_readonly_fields`: per un Admin sono di sola lettura `username`, `is_staff`, `is_superuser`, `groups`, `user_permissions`, `last_login`, `date_joined`.
- `has_change_permission` nega la modifica di staff/Super Admin; `has_delete_permission` è riservato al Super Admin.
- `save_model`: impedisce di disattivare o retrocedere l'ultimo Super Admin attivo (`PermissionDenied`); sincronizza `status` con `is_active` e revoca le sessioni quando cambiano accesso/permessi.
- `delete_model`/`delete_queryset`: impediscono di eliminare l'ultimo (o tutti i) Super Admin attivi.

## Audit e limiti v0.1

- I service sono il punto di aggancio per l'audit (che verrà aggiunto con il pannello amministrativo); in questa fase non esiste ancora il modello `audit_logs`.
- I test di concorrenza su PostgreSQL reale saranno eseguiti quando il servizio database di integrazione/CI sarà attivo; con SQLite `select_for_update` è un no-op ma la logica è già serializzata in transazione.
- L'accesso tecnico dell'operatore al DB resta fuori dal controllo applicativo.

## Test (`backend/tests/test_roles.py`)

- Gruppo Admin creato con `view_user`/`change_user`.
- Utente ordinario non può invocare sospensione, riattivazione, cambio accessi o eliminazione.
- Admin nativo sospende un utente ordinario revocandone le sessioni, non fa accedere l'account sospeso, riattiva senza ripristinare le sessioni.
- Admin non può gestire staff/Super Admin né cambiare ruoli; cambio gruppi via Super Admin revoca le sessioni; gruppi inesistenti rifiutati.
- **T16:** l'ultimo Super Admin attivo non può essere sospeso, retrocesso né eliminato; con due Super Admin la retrocessione del secondo è consentita.
- Django Admin: changelist dell'Admin limitata agli utenti ordinari, campi sensibili readonly, ultimo Super Admin protetto anche da `save_model`/`delete_model`.
