# Cicli di visione e rewatch (v0.3, LIB-06)

Implementazione di `plan.md` §7.2 e §15.2 per la cronologia dei cicli di visione (rewatch) senza perdere lo storico.

## Modello

- `apps.library.WatchCycle` (`watch_cycles`): `user_anime` FK (CASCADE), `cycle_number` ≥ 1, `progress` ≥ 0, `started_on`/`completed_on` opzionali, `created_at`; UQ(`user_anime`, `cycle_number`), CHECK su progresso e numero ciclo.
- **Ciclo corrente** = ciclo con `cycle_number` massimo; rispecchia sempre `UserAnime.progress`, `started_on`, `completed_on` del record personale (sincronizzato da creazione, `+1`, aggiornamenti manuali di progresso/stato/date). I cicli precedenti conservano il proprio progresso e le proprie date.
- Migrazione `library.0004_watchcycle` crea la tabella e **esegue il backfill** del ciclo 1 per tutti i record esistenti (progresso e date correnti), senza perdere storia; `started_on`/`completed_on` di quel primo ciclo restano quelli del record.
- Eliminare il record personale elimina a cascata i cicli; eliminare un anime non è possibile con record attivi (stessa FK CASCADE).

## API

| Metodo e percorso | Descrizione |
| --- | --- |
| `GET /api/v1/library/{animeId}/cycles` | Restituisce `{animeId, currentCycleNumber, totalEpisodesWatched, cycles: [{id,cycleNumber,progress,startedOn,completedOn}], entry}` per il proprio record (404 se assente/non proprio, 401 senza sessione). `totalEpisodesWatched` = somma dei progressi di tutti i cicli. |
| `POST /api/v1/library/{animeId}/cycles` | Avvia un rewatch: body `{version, startedOn?}`. Solo per record in stato `COMPLETED` (altrimenti 400 `VALIDATION_ERROR`); versione obbligatoria (obsoleta → 409 `VERSION_CONFLICT` con `currentVersion`); crea il ciclo successivo con progresso 0, azzera il progresso corrente, imposta stato `WATCHING`, `completedOn` null e `startedOn` al valore fornito; incrementa `version`; registra l'evento di attività (`STATUS_CHANGED` `COMPLETED→WATCHING` con numero ciclo). Restituisce lo stesso schema della GET. |

Il `+1` idempotente (`POST /library/:animeId/progress`) e gli aggiornamenti manuali (`PATCH/PUT`) aggiornano il solo ciclo corrente; gli altri cicli restano invariati. Il comportamento v0.1 del record (un solo record corrente) è preservato.

## Metriche riverse

- **Statistiche (`GET /api/v1/stats/me`):** `episodesWatched` e `estimatedMinutes` sono ora la **somma su tutti i cicli tracciati** (inclusi i rewatch); `entriesWithoutDuration` considera i titoli con durata mancante e progresso complessivo > 0. I campi derivati da stato, voti, generi e date del record restano invariati. Documentazione aggiornata in [`advanced-stats.md`](advanced-stats.md).
- **Export/import JSON:** ogni entry esporta `watchCycles` (`[{cycleNumber, progress, startedOn, completedOn}]`); l'import accetta `watchCycles` e sostituisce lo storico dei cicli del record (creazione o sovrascrittura), con validazione: lista non vuota, numeri ciclo positivi e univoci, progresso non negativo e progresso del ciclo più recente uguale al campo `progress` della riga (altrimenti riga non valida). L'export CSV non include i cicli (restano nell'export JSON completo).

## UI

Nella scheda anime, nella colonna della libreria, card «Cicli di visione (rewatch)»: elenco dei cicli con badge testuale «Ciclo corrente»/«Storico», progresso e date, totale «N episodi in tutti i cicli», pulsante «Inizia rewatch» visibile solo per stato `COMPLETED` con conferma inline esplicita (avvisa che il progresso corrente verrà azzerato e lo storico resta) e pulsante «Confermi: inizia rewatch». Errori/avvisi tramite `role="alert"`/`role="status"`; il rewatch aggiorna subito record e cicli restituiti dall'API.

## Test

- `backend/tests/test_watch_cycles.py`: sincronizzazione ciclo 1 con progresso manuale, `+1` e date/completamento; regole rewatch (solo COMPLETED, versione obsoleta 409, isolamento 404), storico ciclo 1 preservato dopo azzeramento, incremento sul solo ciclo corrente, cicli 2 e 3, statistiche episodi/minuti sommati su tutti i cicli (incluso record non completato), export JSON `watchCycles`, roundtrip export→delete→import con ripristino dei cicli e validazione `watchCycles` incoerente.
- E2E Playwright: su scheda anime verifica «Ciclo corrente» e «2 episodi in tutti i cicli» dopo i due `+1`; axe e smoke mobile restano verdi.
