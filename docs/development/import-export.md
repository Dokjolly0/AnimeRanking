# Export CSV e importazione liste (v0.3)

Implementazione di `plan.md` §19 (OPS-03 export CSV; IMP-01 preview/commit import) oltre all'export JSON v0.1.

## Export CSV — `GET /api/v1/me/export/csv`

- Risposta `text/csv; charset=utf-8`, `Content-Disposition: attachment; filename="animerank-export.csv"`, `Cache-Control: private, no-store`; stessa soglia di throttle dell'export JSON (10/ora, scope `export`); 401 senza sessione.
- Intestazioni: `animeId,title,titleOriginal,format,year,status,progress,score,startedOn,completedOn,favorite,priority,privateNote,tags,secondaryRatings,reviewSpoiler,reviewVisibility,reviewBody,externalProvider,externalId`.
- UTF-8 senza BOM, quoting `csv.QUOTE_MINIMAL` (virgole, virgolette e newline nei testi sono gestiti dal writer), newline `\n`, record ordinati come l'export JSON. Solo dati dell'utente.
- **Neutralizzazione formule spreadsheets:** ogni campo testuale (titolo, titolo originale, nota, tag, voti secondari testuali, corpo recensione, provider/ID esterno) che inizia con `=`, `+`, `-`, `@`, tab o CR viene prefissato con `'` (apostrofo). I campi numerici/booleani/di stato restano canonici.
- `tags`: nomi separati da `;`; `secondaryRatings`: `criterio=valore` separati da `;`; prima `externalRef` in `externalProvider`/`externalId` (l'export JSON conserva tutti i reference).

## Importazione — API

| Metodo e percorso | Descrizione |
| --- | --- |
| `POST /api/v1/imports/preview` | `multipart/form-data` con `file` (max 2 MB, max 5000 righe) e `conflictStrategy` (`keep_local` default, `overwrite`, `manual`). Rileva JSON/CSV da estensione o contenuto, valida e crea un `ImportJob` in `PREVIEWED` **senza scrivere dati personali**; risponde 201 con conteggi e righe. |
| `GET /api/v1/imports/{id}` | Anteprima del proprio job (altrui/inesistente → 404). |
| `POST /api/v1/imports/{id}/commit` | Conferma il job; corpo JSON opzionale `{"resolutions": {"<riga>": "overwrite"}}` per la strategia `manual` (vuoto/assente = conserva locale). Commit idempotente: su un job già `COMMITTED` restituisce lo stesso resoconto senza riapplicare nulla. |

Tutti gli endpoint richiedono sessione; preview e commit richiedono CSRF. Campi extra nel corpo commit → 400 `VALIDATION_ERROR`.

### Formati accettati

- **JSON AnimeRank** (`schemaVersion: 1`, proprio export): `{schemaVersion: 1, entries: [...]}`; ogni entry accetta `title`, `animeRef.externalRefs[]`, `format`, `year`, `status`, `progress`, `score`, `startedOn`, `completedOn`, `favorite`, `priority`, `privateNote`, `tags` (`[{name,color,spoiler}]`), `secondaryRatings` (`[{criterionKey,score}]`), `review` (`{body,spoiler,visibility}` o `null`). Campi ignorati: `collections` e metadati non elencati. `review: null` in sovrascrittura elimina la recensione locale; lista `tags: []`/`secondaryRatings: []` esplicita svuota le rispettive collezioni.
- **CSV**: UTF-8 (BOM opzionale), virgola, `csv.DictReader`; intestazioni riconosciute senza distinzione di maiuscole; **colonna `title` obbligatoria**, le altre colonne dell'export CSV sono opzionali. Le celle vuote non sono considerate campi forniti (in sovrascrittura non cancellano valori locali). `format`/`year` sono suggerimenti di match; `tags` separate da `;`; `secondaryRatings` `chiave=valore;…`; `reviewBody`/`reviewSpoiler`/`reviewVisibility` opzionali; `externalProvider`+`externalId`.
- Score: scala 1,0–10,0 con al massimo una cifra decimale (virgola o punto), convertito in decimi interi; valori fuori scala/booleani/precisione eccessiva → riga non valida. Stati: `PLANNING/WATCHING/COMPLETED/PAUSED/DROPPED`; priorità: `LOW/NORMAL/HIGH`; date ISO `YYYY-MM-DD`; booleani `true/false/1/0/yes/no/si/sì`; visibilità recensione `PRIVATE/FRIENDS/PUBLIC`.
- Errori di file (vuoto, >2 MB, byte NUL, non UTF-8, JSON malformato/schemaVersion≠1, `entries` non lista, CSV senza `title`, >5000 righe, strategia ignota) → 400 `VALIDATION_ERROR`. Errori di singola riga → riga `invalid` con messaggio, il resto prosegue.

### Associazione al catalogo e categorie di anteprima

1. **ID esterno documentato:** lookup `AnimeExternalRef(provider, external_id)`; un solo anime distinto → match; più anime distinti → non associato ambiguo.
2. **Titolo/anno/formato:** titolo normalizzato con `normalize_title` confrontato con `AnimeTitle.normalized_title`; se forniti, filtro su anno di `start_date` e formato. Un solo candidato → match; zero → non associato; più candidati → non associato ambiguo (**nessuna unione automatica**). Nessun anime viene creato nel catalogo e nessuna fusione per solo titolo.
3. **Categorie:** `new` (anime associato, nessun record personale), `duplicate` (record esistente con tutti i campi forniti uguali), `conflict` (record esistente con differenze nei campi forniti; `differences` elenca i campi), `unmatched` (non associato), `invalid` (errore di riga). Conteggi: `total`, `new`, `duplicates`, `conflicts`, `unmatched`, `invalid`.

### Commit e risoluzione conflitti

- Eseguito in transazione con lock sul job; ogni riga in savepoint: un errore di riga (es. progresso oltre il totale episodi, criterio non applicabile) viene registrato in `errors` e non compromette le altre.
- `new` → creazione record personale (default `PLANNING`, progresso 0, priorità `NORMAL`) e applicazione di tag (creati se assenti per l'utente), voti secondari e recensione se presenti.
- `duplicate` → ignorato (conteggio `duplicates`).
- `conflict` → `keep_local` (default, nessuna modifica), `overwrite` (aggiorna solo i campi forniti con `version` corrente e sostituisce tag/voti secondari/recensione quando presenti nella sorgente), `manual` (scelta per riga in `resolutions`, default `keep_local`; valore non valido → errore di riga). I campi non forniti (es. CSV parziale) restano invariati: note e voti locali non vengono persi senza scelta esplicita.
- `unmatched`/`invalid` → saltati e conteggiati (`skippedUnmatched`/`skippedInvalid`). Risultato: `{counts: {created, updated, keptLocal, duplicates, skippedUnmatched, skippedInvalid, errors}, errors: [{row,title,message}], committedAt}`.
- Reimportare lo stesso file dopo il commit non duplica record: le righe risultano duplicate/conflitto secondo i dati correnti. Il payload normalizzato dell'anteprima (`preview_data`) viene eliminato dopo il commit; il job conserva solo metadati/conteggi e viene rimosso da `cleanup_import_jobs` (default 24 ore, minimo 1 ora). Nessun file temporaneo è scritto su disco.

## UI (Impostazioni)

Nella sezione «I tuoi dati» è disponibile «Scarica export CSV» (blob same-origin, nome `animerank-export.csv`). La nuova sezione «Importa dati» offre input file `.json/.csv`, select strategia conflitti (`Conserva locale`, `Sovrascrivi`, `Seleziona manualmente per riga`), «Anteprima importazione» con conteggi (Nuovi, Duplicati, Conflitti, Non associati, Non validi), dettaglio espandibile di conflitti/non associati/errori, select per riga in modalità manuale, «Conferma importazione» e resoconto finale (Creati, Aggiornati, Conservati, Errori, duplicati/saltati ed elenco errori). Tutte le sezioni hanno `role="status"`/`role="alert"` e label esplicite; il caricamento multipart usa `fetch` same-origin con `X-CSRFToken` (il client generato copre GET/commit JSON).

## Test

- `backend/tests/test_imports.py`: export CSV (header, quoting, neutralizzazione `= + - @`, valori numerici, isolamento, 401), export JSON aggiornato (`format`/`year`), anteprima JSON con tutte le categorie e commit idempotente, reimport senza duplicati, isolamento job tra utenti, strategie `manual`/`overwrite`/`keep_local` e CSV parziale che preserva i campi non forniti, risoluzione manuale non valida, roundtrip export JSON → cancellazione → import con ripristino di campi/tag/voti secondari/recensione, validazioni file/CSRF/dimensione/estensione, errore di riga in savepoint, cleanup job.
- E2E Playwright: download export CSV e verifica contenuto; upload del JSON esportato in Impostazioni, anteprima con `Duplicati 1`/`Conflitti 0`, conferma con `Creati 0`; axe e smoke mobile 360 px verdi su Impostazioni.
