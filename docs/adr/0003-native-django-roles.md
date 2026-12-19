# ADR-0003 — Ruoli e permessi con auth nativa Django

- **Stato:** Accettata
- **Data:** 2026-12-19
- **Decisione collegata:** §3.2, §12.1 di [`plan.md`](../../plan.md)
- **Esito implementazione:** gruppo nativo `Admin` creato via migration e permessi `view_user`/`change_user` sincronizzati in `post_migrate`; service transazionali in `apps/accounts/services.py`; protezione dell'ultimo Super Admin e restrizioni `UserAdmin` verificate in `backend/tests/test_roles.py`.

## Contesto

Il piano funzionale descrive i ruoli Super Admin, Admin e User con una matrice di permessi. Un secondo sistema di ruoli/permessi accanto a quello di Django (colonna `role` autorevole, costanti parallele, controlli sparsi) diventerebbe incoerente e difficile da testare.

## Opzioni considerate

- **Colonna `role` + guardie applicative proprie** — scartata: duplica `Group`/`Permission` e può divergere dai permessi effettivi.
- **Solo `is_superuser`/`is_staff` con if sparsi** — insufficiente per permessi granulari.
- **Gruppi e permessi nativi Django come unica fonte** — scelta.

## Decisione

1. **Fonte unica di verità:** autenticazione nativa Django (`Group`, `Permission`, `is_staff`, `is_superuser`). Il modello utente personalizzato non contiene una colonna `role` autorevole; l'etichetta di ruolo mostrata in UI è derivata da `is_superuser`/`is_staff`/gruppi.
2. **Super Admin:** utente attivo con `is_superuser=True`, creato da `bootstrap_admin`. L'ultimo Super Admin attivo è protetto da service transazionale con lock; la revoca degli altri non è possibile senza successione documentata.
3. **Admin:** utente attivo con `is_staff=True` e appartenente al gruppo `Admin`, con permessi Django espliciti assegnati da una data migration per le sole azioni consentite. Non può modificare `is_superuser`, `is_staff` altrui, gruppi, configurazione, provider o backup.
4. **User:** utente attivo autenticato senza `is_staff`; accede solo ai propri dati tramite controlli di ownership in query e service.
5. **Applicazione:** permission class Django Ninja che delegano a `user.has_perm(...)`, più controlli object-level in query/service. Nessuna costante di permesso parallela e nessun controllo sparso `role == ...`.
6. **Modifiche privilegiate:** assegnazione di gruppi e flag `is_staff`/`is_superuser` passa da service dedicati con audit e protezioni gerarchiche; Django Admin modifica gruppi/permessi nativi, non un sistema parallelo.

La matrice in `plan.md` §3.2 resta la specifica funzionale; i nomi dei permessi e dei gruppi saranno materializzati in una data migration in M1.

## Conseguenze

- Un solo posto da controllare per i permessi; i test possono usare le API native di Django (`force_login`, `permissions`, `Group`).
- I modelli con dati personali restano esclusi o redatti nel Django Admin perché il permesso di modello non deve equivalere a lettura indiscriminata dei dati.

## Verifica

- Test T15: un utente non privilegiato che tenta di modificare flag/permessi o dati altrui riceve 403 senza modifiche.
- Test T16: eliminazione/retrocessione dell'ultimo Super Admin impedita anche con richieste concorrenti.
- Test del command `bootstrap_admin` e della data migration dei gruppi.
