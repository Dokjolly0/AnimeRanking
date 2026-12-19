# Manutenzione, troubleshooting e recovery

Procedure rapide per l'istanza self-hosted AnimeRank v0.1. Riferimenti: [`../development/deployment.md`](../development/deployment.md), [`backup.md`](backup.md), [`../development/rate-limiting.md`](../development/rate-limiting.md), [`../development/e2e.md`](../development/e2e.md).

## Manutenzione periodica

Nessun worker dedicato: i comandi si lanciano manualmente o da cron/Task Scheduler dell'host.

```powershell
# Bucket del throttle più vecchi della retention (default 24h)
docker compose exec api python manage.py cleanup_rate_limits

# Chiavi di idempotenza del progresso scadute (retention 24h)
docker compose exec api python manage.py cleanup_idempotency_keys

# Eventi di attività oltre la retention per le statistiche mensili (default 730 giorni, minimo 30)
docker compose exec api python manage.py cleanup_user_activity --retention-days 730

# Job di importazione e payload di anteprima oltre le 24 ore (default 24, minimo 1)
docker compose exec api python manage.py cleanup_import_jobs --retention-hours 24

# Backup giornaliero cifrato + manifest (dall'host o container con client PostgreSQL e age/gpg)
python scripts/backup/backup_postgres.py --output-dir <cartella> --encryption age --recipient <chiave-pubblica>
```

- **Backup:** giornaliero e prima di ogni aggiornamento importante; dettagli, retention e chiave separata in [`backup.md`](backup.md).
- **Restore-check:** prova trimestrale e prima di rilasci maggiori su database isolato con `scripts/backup/restore_check.py`; registrare report, data e durata.
- **Aggiornamenti:** backup → `git pull` → `docker compose up -d --build` (l'entrypoint di `api` applica le migrazioni) → `docker compose ps` e verifica health check. Per modifiche di schema incompatibili usare expand/contract.
- **Log:** `docker compose logs -f api web caddy db`; non contengono password né token (le credenziali non vengono loggate).
- **Stato operativo nella dashboard admin:** dopo backup/restore-check registrare l'esito con `docker compose exec api python manage.py record_ops_status --kind backup|restore-check --outcome success|failure --note "..."`; `/admin/` (sessione + MFA) mostra conteggi piattaforma, stato DB, provider/gate e ultimi esiti.

## Troubleshooting

| Sintomo | Causa probabile | Rimedio |
| --- | --- | --- |
| `502`/`504` da Caddy | `api` o `web` non healthy | `docker compose ps`, `docker compose logs api web`; controllare `DJANGO_ALLOWED_HOSTS`, `DATABASE_URL`, migrazioni fallite. |
| `DisallowedHost` o health check `api` rosso | `DJANGO_ALLOWED_HOSTS` senza dominio o senza `localhost,127.0.0.1` | Aggiungere dominio pubblico e `localhost,127.0.0.1` in `.env`, poi `docker compose up -d`. |
| Login sempre `403 CSRF_FAILED` | Origini non allineate (`APP_BASE_URL` / dominio / schema HTTPS) o cookie `__Host-` usati in HTTP | Accedere via HTTPS sul dominio configurato; verificare `APP_BASE_URL` e `CSRF_TRUSTED_ORIGINS` coerenti. |
| `429` al login con `Retry-After` | Lockout `django-axes` (5 tentativi falliti/15 min per username+IP) | Attendere la finestra oppure, da operatore: `docker compose exec api python manage.py axes_reset`. |
| `429` sulle API | Throttle DB-backed (120 mutazioni/min per utente, export 10/h) | Attendere la finestra; verificare/ripulire i bucket con `cleanup_rate_limits`. |
| Sessione scaduta/revocata: `401` e ritorno a `/login` | Logout-all, sospensione, reset password, cambio permessi o scadenza sessione | Nuovo login. La riattivazione dell'account non ripristina le sessioni precedenti. |
| `409` durante +1 o salvataggio scheda | Versione record modificata in un'altra scheda | Ricaricare la scheda e riapplicare la modifica; il server resta la fonte di verità. |
| Dati esterni «Non disponibile dalla fonte» | Nessun provider autorizzato configurato, snapshot mancante o fonte offline | Comportamento atteso: nessun voto inventato. Usare catalogo manuale/quick-add. |
| Crash loop `api` all'avvio | Variabili obbligatorie mancanti (`DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `APP_BASE_URL`, `DATABASE_URL`) o DB non pronto | Leggere `docker compose logs api`; `prod.py` fallisce subito con messaggio esplicito. |
| `next dev` mostra avvisi «Could not validate that a segment … instant navigation» | Avviso non bloccante di Next 16 in sviluppo con `cacheComponents` | Non blocca test né build; verificare con `pnpm build`. |

## Recovery

1. **Errore applicativo dopo un aggiornamento:** ripristinare l'immagine/commit precedente o, se lo schema è già cambiato, eseguire un restore completo.
2. **Restore completo su database nuovo:** creare un database vuoto (nome contenente `restore`/`check`/`test` o `--allow-any-database` esplicito), eseguire `scripts/backup/restore_check.py` con il backup cifrato e la chiave privata custodita separatamente; verificare report `status: "ok"` e conteggi attesi. Per la promozione in produzione, fermare `api`/`web`, sostituire il database con quello ripristinato (o ripristinare sul DB di produzione solo con procedura approvata e backup preventivo), riavviare e verificare `/api/v1/health/ready`, login MFA ed export.
3. **Chiave di decifratura smarrita:** i backup non sono recuperabili; ripristinare la custodia della chiave separata e generare nuovi backup con la nuova chiave.
4. **Account Super Admin bloccato (MFA persa):** da operatore con accesso al container, rimuovere l'autenticatore TOTP dell'utente tramite shell Django (`manage.py shell`) o ricreare un Super Admin con `bootstrap_admin --force`; nessun endpoint web aggira la MFA. Registrare l'operazione.
5. **Dati corrotti/incidenti:** fermare lo stack, preservare i log e un backup dello stato corrente, ripristinare l'ultimo backup verificato, cambiare le credenziali interessate (password, chiavi TOTP, `DJANGO_SECRET_KEY` invalida le sessioni esistenti).

## Verifica

- La procedura di backup/restore reale con PostgreSQL e `age` è stata eseguita in locale ed è documentata in [`backup.md`](backup.md).
- Le procedure di recovery su host di produzione (promozione del restore, reset MFA operativo, riavvio completo con volumi persistenti) restano da provare in staging prima del rilascio.
