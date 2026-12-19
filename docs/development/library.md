# Libreria personale e tracker (v0.1)

App Django `apps.library`: stato di visione, progresso episodi, voto personale in decimi, preferiti, priorità watchlist, date, note private, versione ottimistica e idempotenza del `+1`. I record appartengono sempre all'utente derivato dalla sessione; nessun endpoint accetta `userId` dal client.

## Modelli (`apps/library/models.py`)

- **`UserAnime`** (`user_anime`): `user` FK, `anime` FK (`catalog.Anime`), `status`, `progress`, `score_tenths` (10–100 o `NULL`), `favorite`, `priority`, `started_on`, `completed_on`, `private_note`, `version` (default 1), `created_at`, `updated_at`.
  - Stati: `PLANNING` (da guardare), `WATCHING` (in visione), `COMPLETED`, `PAUSED`, `DROPPED`; mutuamente esclusivi.
  - Priorità: `LOW`, `NORMAL`, `HIGH`.
  - Vincoli: UQ `(user, anime)`; CHECK `score_tenths` tra 10 e 100 o `NULL`; `version >= 1`; indici `(user, status, updated_at)` e `(user, score_tenths)`.
- **`IdempotencyKey`** (`idempotency_keys`): `user`, `action_key`, `request_hash`, `response_status`, `response_metadata`, `created_at`, `expires_at`; UQ `(user, action_key)`, indice su `expires_at`. Conservazione 24 ore (cleanup tramite management command/cron in un task successivo).

I modelli personali **non sono registrati nel Django Admin**: l'amministratore non li legge né li modifica.

## Service (`apps/library/services.py`)

Tutte le mutazioni passano dal service, in transazione:

- **`score_to_tenths(Decimal|null)`** / `tenths_to_score`: conversione esatta con `Decimal`; solo voti 1,0–10,0 con al massimo una cifra decimale; `None` = non valutato (distinto da 0).
- **`create_library_entry`**: crea il record per `(user, anime)`; se esiste già restituisce quello esistente (`created=False`) senza sovrascriverlo. Valida stato, priorità, progresso rispetto a `episode_count` noto, date coerenti (fine ≥ inizio), nota ≤ 5000 caratteri.
- **`update_library_entry(..., version=...)`**: aggiorna solo i campi forniti (sentinel `UNSET`); richiede la `version` corrente. Se obsoleta → `VersionConflictError(current_version)`. Incrementa `version` e aggiorna `updated_at`; quando lo stato diventa `COMPLETED` e `completed_on` è assente imposta la data odierna (senza allineare automaticamente il progresso). Non completa mai automaticamente titoli in corso.
- **`increment_progress(user, anime_id, idempotency_key)`**: incremento `+1` atomico e idempotente.
  1. Valida `Idempotency-Key` come UUID canonico.
  2. In transazione blocca la riga `user_anime` (`select_for_update`) e verifica l'esistenza del record.
  3. Se la chiave `(user, action_key)` esiste già: se `request_hash` coincide restituisce lo snapshot memorizzato senza incrementare; altrimenti `IdempotencyKeyReuseError` (409).
  4. Se il totale episodi è noto ed è già raggiunto → `ProgressLimitError` (409), nessuna modifica e nessuna chiave salvata.
  5. Incrementa `progress` e `version` con espressioni atomiche, salva snapshot camelCase in `response_metadata` e restituisce lo snapshot.
  - Le richieste concorrenti sullo stesso titolo si serializzano sul lock della riga; una corsa residua su anime diversi con la stessa chiave è gestita dall'`IntegrityError` con replay/riuso.
- **`serialize_tracking(entry)`**: snapshot camelCase usato nelle risposte e per il replay idempotente.
- **`delete_library_entry`**: rimuove il record dell'utente; `LibraryNotFoundError` se assente.

## API (`/api/v1/library`, cursor e risposte camelCase)

Tutti gli endpoint richiedono sessione valida (`SessionAuth`); le mutazioni richiedono anche CSRF. La risposta usa `APISchema` (snake_case in Python, camelCase in JSON).

| Metodo e percorso | Corpo / header | Risposta |
|---|---|---|
| `GET /api/v1/library/{animeId}` | — | `200` record personale (`TrackingOut`) o `404` se non presente per l'utente; `401` senza sessione |
| `PUT /api/v1/library/{animeId}` | `LibraryCreateRequest` (tutti opzionali: `status` default `PLANNING`, `progress` 0, `score`, `favorite`, `priority`, `startedOn`, `completedOn`, `privateNote`) | `201` creato / `200` esistente invariato; `404` anime inesistente; `400/422` input non valido |
| `PATCH /api/v1/library/{animeId}` | `LibraryUpdateRequest`: `version` obbligatoria + campi da aggiornare | `200` record aggiornato; `409 VERSION_CONFLICT` con `details.currentVersion`; `400` regole di dominio; `404`; `422` schema |
| `POST /api/v1/library/{animeId}/progress` | header `Idempotency-Key: <UUID>` (obbligatorio) | `200` snapshot; replay stessa chiave → stessa risposta; `409 PROGRESS_LIMIT_REACHED` o `IDEMPOTENCY_KEY_REUSED`; `400` header mancante/non UUID; `404` record assente |
| `DELETE /api/v1/library/{animeId}` | — | `204`; `404` se assente |
| `GET /api/v1/library` | query `status`, `favorite`, `limit` (1–50, default 20), `cursor` | `{items, total, nextCursor}`; ogni item contiene i campi tracking + `anime` (riepilogo catalogo con generi) |

Dettagli:

- `score` accetta numero JSON o stringa con punto/virgola (es. `9.5`, `"8,5"`), massimo una cifra decimale, tra 1,0 e 10,0; `null` azzera la valutazione. Il DB salva sempre `score_tenths`.
- `PUT` è idempotente per `(utente, anime)`: la seconda chiamata non duplica e non modifica; per aggiornare usare `PATCH` con `version`. `GET /library/{animeId}` restituisce il singolo record dell'utente (usato dalla scheda anime) o `404` se non in lista.
- `PATCH` rifiuta `null` sui campi non annullabili (`status`, `progress`, `favorite`, `priority`); `score`, date e nota sono annullabili.
- La lista è ordinata per `-updated_at, -id`; il cursore è firmato (`api/cursor.py`, salt `library.list`, payload `{v, sort, filters, updated_at, id}`) e vincolato ai filtri correnti (`filters`). Cursore manomesso o riusato con filtri diversi → `400` envelope `INVALID_CURSOR`. Ogni utente vede solo i propri record.
- Errori di dominio mappati nell'envelope `{"error": {"code", "message", "requestId", "details"?}}`: `VALIDATION_ERROR` (400), `VERSION_CONFLICT` (409), `IDEMPOTENCY_KEY_REUSED` (409), `PROGRESS_LIMIT_REACHED` (409); gli errori di schema Pydantic mantennero lo status `422` standard di Django Ninja.

## Note su concorrenza e limiti v0.1

- La logica di concorrenza è serializzata su riga (`select_for_update`) e testata a livello di servizio/API; i test multi-thread su PostgreSQL reale saranno eseguiti nel task di integrazione/CI con database Postgres (su SQLite `select_for_update` è un no-op e il test DB è in memoria).
- Rewatch/cicli multipli, tag e criteri secondari non fanno parte della v0.1.
- La lista usa un cursore keyset semplice e indici di base; nessuna ottimizzazione avanzata preventiva.

## Test (`backend/tests/test_library.py`)

- Conversioni voto (1,0/9,5/10,0, fuori scala, precisione eccessiva, `None`).
- `PUT` idempotente per utente, isolamento tra utenti, errori su anime inesistente/progresso non valido/oltre totale.
- Sessione/CSRF obbligatori sulle mutazioni; GET non richiede CSRF.
- `PATCH`: aggiornamento campi, voto `9.5` e `"8,5"`, azzeramento a `null`, versionamento, `409 VERSION_CONFLICT` con `currentVersion`, rifiuto voti non validi, progresso oltre totale, `null` su campi non annullabili, record inesistente.
- `COMPLETED` imposta `completedOn` se mancante; totale sconosciuto con progresso 7; date incoerenti rifiutate senza modifiche.
- `+1`: incremento atomico, replay stessa chiave senza doppio conteggio, chiave nuova, limite episodi 409 senza salvare chiave, riuso chiave su altro anime 409, header mancante/non UUID 400, record assente 404, replay diretto del service.
- `DELETE` 204/404 e isolamento tra utenti.
- Lista: `401` anonimo, isolamento, filtri `status`/`favorite`, paginazione con cursore firmato, riuso con filtri diversi/cursore manomesso → `400 INVALID_CURSOR`.
