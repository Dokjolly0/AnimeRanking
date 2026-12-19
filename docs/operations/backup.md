# Backup, cifratura e restore-check (operations)

Procedure operative per `plan.md` §18.4. Script: `scripts/backup/backup_postgres.py` e `scripts/backup/restore_check.py` (solo libreria standard Python 3.11+, richiedono nel PATH `pg_dump`, `pg_restore`, `psql` e, per la cifratura, `age` oppure `gpg`). Non è previsto alcun endpoint web di restore.

## Principi

- Dump PostgreSQL **giornaliero** e prima di ogni aggiornamento/migrazione importante, con formato custom `pg_dump`.
- **Chiave separata dal backup:** lo script di backup usa solo la chiave pubblica/recipient (`--recipient`); la chiave privata di decifratura non viene mai letta né salvata dallo script di backup e va custodita fuori dal server/bucket dei backup (secret manager o custodia dell'operatore). La copia off-site è protetta con permessi minimi.
- La password del database non compare mai negli argomenti dei processi né nei manifest/report: viene passata a `pg_dump`/`pg_restore`/`psql` tramite variabili d'ambiente `PGPASSWORD` derivate da `DATABASE_URL`.
- Retention suggerita: 7 giornalieri + 4 settimanali, da adattare a capacità e privacy; rimuovere i backup oltre retention solo dopo aver verificato l'ultimo restore-check riuscito.
- I backup dei dati propri sono distinti dalla cache provider; rispettare i termini del provider per i metadati esterni.

## Backup cifrato

```powershell
# esempi (variabili d'ambiente o argomenti)
$env:DATABASE_URL = "postgresql://animerank:<password>@db:5432/animerank"
$env:BACKUP_DIR = "D:\backups\animerank"
$env:BACKUP_ENCRYPTION = "age"
$env:BACKUP_RECIPIENT = "age1..."   # chiave PUBBLICA age (o recipient gpg)
python scripts\backup\backup_postgres.py
```

Equivalente con argomenti: `--database-url`, `--output-dir`, `--encryption age|gpg|none`, `--recipient`, `--allow-plaintext` (necessario per `none`: solo sviluppo/test), `--pg-dump`, `--age-binary`, `--gpg-binary`, `--timestamp` (test).

Passi eseguiti dallo script:

1. `pg_dump --format=custom --no-owner --no-privileges --file <temp.dump>` in una directory temporanea; se il dump è assente/vuoto → errore.
2. Cifratura: `age -r <recipient> -o <final>.dump.age <temp.dump>` oppure `gpg --batch --yes --trust-model always --encrypt --recipient <recipient> --output <final>.dump.gpg <temp.dump>`; con `none --allow-plaintext` copia il dump in chiaro (solo dev).
3. Scrittura del manifest `animerank-<timestamp><suffisso>.manifest.json`: `schemaVersion`, `createdAt`, `filename`, `encrypted`, `encryption`, `sha256` del file finale, `sizeBytes`, `format: "pg_dump-custom"`, `database: {host, port, name}` (senza credenziali).
4. In caso di errore: codice di uscita `1`, rimozione di eventuali file parziali, dump temporaneo eliminato.

Esecuzione schedulata (cron dell'host, nessun worker dedicato):

```cron
# Linux — ogni giorno alle 03:15
15 3 * * * cd /srv/animerank && /srv/animerank/.venv/bin/python scripts/backup/backup_postgres.py >> /var/log/animerank-backup.log 2>&1
```

Su Windows usare Task Scheduler con `python.exe` e lo script come argomento, memorizzando `DATABASE_URL`/`BACKUP_RECIPIENT` in variabili macchina o un file protetto, non in chiaro nei log.

## Restore-check su database isolato

```powershell
$env:RESTORE_TARGET_DATABASE_URL = "postgresql://animerank:<password>@localhost:5432/animerank_restore_check"
python scripts\backup\restore_check.py `
  --backup D:\backups\animerank\animerank-20261219T031500Z.dump.age `
  --encryption age `
  --identity-file C:\keys\animerank-age-identity.txt `
  --report D:\restore-checks\2026-12-19.json
```

- **Protezione del target:** il nome del database target deve contenere `restore`, `check` o `test`; altrimenti lo script si rifiuta di procedere salvo `--allow-any-database` esplicito. Il target deve essere un database isolato di verifica, mai la produzione.
- Passi: decifratura in directory temporanea (`age -d -i <identity>` oppure `gpg --decrypt`), `pg_restore --clean --if-exists --no-owner --no-privileges --exit-on-error --dbname <target> <temp.dump>`, controlli via `psql`.
- **Controlli eseguiti:** conteggi delle tabelle reali `accounts_user`, `anime`, `user_anime`, `anime_titles` (solo lettura, senza esporre contenuti) e integrità: `user_anime` senza utente in `accounts_user`, `user_anime` senza anime, `anime_titles` senza anime, voti `score_tenths` fuori scala 10–100 (tutti devono essere `0`). Il report usa le chiavi brevi `users`, `anime`, `user_anime`, `anime_titles`.
- **Report JSON** (default `<backup>.restore-check.json` o `--report`): `schemaVersion`, `checkedAt`, `backup`, `target: {host, port, name}` (senza password), `status: "ok" | "failed"`, `checks: [{name, ok, value}]`, `counts`; in caso di errore `error` e codice di uscita `1`.
- Cadenza suggerita: almeno **trimestrale e prima di ogni rilascio maggiore**; esito, data e durata vanno registrati. Un backup mai ripristinato non è considerato valido.
- **Registrazione nella dashboard admin:** dopo ogni backup/restore-check registrare l'esito sintetico (senza contenuti) con `docker compose exec api python manage.py record_ops_status --kind backup --outcome success --note "..."` (oppure `--kind restore-check --outcome success|failure`). La dashboard di `/admin/` mostra data, esito e nota degli ultimi eventi.
- Obiettivi RPO 24 h / RTO 2–4 h da verificare con prova pratica sul proprio host, non garantiti a priori.

## Verifica eseguita in questo task

- Test unitari in `tests/test_backup_scripts.py` con `subprocess`/`shutil.which` simulati: parsing URL/env PG senza password in chiaro, dump+manifest age con sha256, rifiuto del backup in chiaro senza flag esplicito, backup in chiaro di sviluppo, fallimento senza file parziali, restore-check riuscito su DB isolato con report e conteggi, rilevamento di fallimento di integrità, rifiuto di target non isolato.
- **Prova reale eseguita** (Docker attivo, PostgreSQL 17 del servizio `db` di Compose, container `python:3.11-slim` con `postgresql-client` e `age` reali): `backup_postgres.py --encryption age` ha prodotto dump cifrato + manifest con `sha256`; `restore_check.py` ha decifrato con `age`, eseguito `pg_restore --clean --if-exists` sul database isolato `animerank_restore_check` e scritto il report con `status: "ok"`, conteggi (`accounts_user`: 1) e tutti i controlli di integrità a `0`. La prova reale ha rilevato e fatto correggere un bug nei nomi tabella delle query (`users` → `accounts_user`), ora coperto anche dal test unitario. La prova con chiave `gpg` e la schedulazione cron/Task Scheduler restano da validare sull'host di produzione/staging.
