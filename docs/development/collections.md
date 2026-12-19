# Collezioni: ranking manuali e filtri salvati (v0.3)

Implementazione di `plan.md` §9.5 e §16 (RANK-04/RANK-05): due tipi separati, entrambi privati per default e di proprietà dell'utente.

## Modello

- `apps.rankings.Collection` (`collections`): `user`, `name` (max 120), `description`, `kind` (`MANUAL`/`DYNAMIC`), `filter_config` JSON nullabile (solo `DYNAMIC`), `visibility` (`PRIVATE` default/`FRIENDS`/`PUBLIC`), `version` (default 1, CHECK ≥ 1), timestamp. Nessun dato privato in Django Admin.
- `apps.rankings.CollectionItem` (`collection_items`): `collection`, `anime`, `position` ≥ 0; UQ(`collection`, `anime`) e UQ(`collection`, `position`). Nessun limite artificiale a 10 elementi (fino a 1000 per singola richiesta di riordino).
- **Manuale:** contiene anime scelti, con posizione stabilita dall'utente; l'ordine non cambia quando cambiano i voti. **Dinamica:** salva una configurazione filtro versionata (`schemaVersion: 1`); i risultati si ricalcolano a ogni richiesta.

## API

| Metodo e percorso | Descrizione |
| --- | --- |
| `GET /api/v1/collections` | Collezioni proprie (id, nome, descrizione, tipo, visibilità, filterConfig, versione, itemCount). |
| `POST /api/v1/collections` | Crea `{name, description?, kind, visibility?, filterConfig?}` → 201. `MANUAL` rifiuta `filterConfig`; `DYNAMIC` lo richiede e lo valida. |
| `GET /api/v1/collections/{id}` | Dettaglio; per le manuali include `items` ordinati (`position`, `animeId`, `anime`); per le dinamiche `items: []`. |
| `PATCH /api/v1/collections/{id}` | Aggiorna nome/descrizione/visibilità/filterConfig con `version` obbligatoria; versione obsoleta → 409 `VERSION_CONFLICT` con `currentVersion`; incrementa `version`. |
| `DELETE /api/v1/collections/{id}` | Elimina collezione ed elementi (cascade) → 204. |
| `POST /api/v1/collections/{id}/items` | Solo manuali: `{version, animeId}` aggiunge in coda; duplicato → 400; anime inesistente → 404. |
| `DELETE /api/v1/collections/{id}/items/{animeId}?version=` | Solo manuali: rimuove e compatta le posizioni; elemento assente → 404. |
| `PUT /api/v1/collections/{id}/order` | Solo manuali: `{version, animeIds}` deve essere una permutazione esatta degli elementi; riordino transazionale con lock; versione obsoleta → 409. |
| `GET /api/v1/collections/{id}/results?limit=&cursor=` | Solo dinamiche: esegue il filtro salvato tramite i servizi di ranking (personale, criterio o esterno), con scope, totale, punteggi e cursore firmato. |

Isolamento: ogni query filtra per owner derivato dalla sessione; collezioni/elementi altrui → 404 neutro. Tutte le mutazioni richiedono CSRF; la risposta personale non è cacheabile. Tutte le operazioni su elementi e riordino usano `select_for_update` sulla collezione e incrementano `version`; il riordino evita collisioni sul vincolo unique spostando prima le posizioni oltre il massimo e riassegnandole 0..n-1 nella stessa transazione.

### Configurazione filtro dinamica (`schemaVersion: 1`)

Chiavi ammesse: `schemaVersion`, `source` (`personal`|`external`|`criterion`), `genres` (lista slug), `genreMode` (`all`|`any`), `status`, `favorite` (bool|null), `yearFrom`, `yearTo` (1900–2100), `format`, `provider` (solo external), `criterion` (obbligatorio e attivo solo con source criterion), `tags` (ID di propri tag), `tagMode`, `spoilerTags`. Chiavi sconosciute, valori fuori dominio, tag di altri utenti, criteri inattivi → 400 `VALIDATION_ERROR`. Il cursore dei risultati lega collezione, versione, hash della configurazione, sorgente e chiave keyset: modificare la collezione o riusare il cursore su un'altra collezione → 400 `INVALID_CURSOR`.

## Export JSON

L'export include `collections` con metadati, `filterConfig`, `version` e, per le manuali, `items` (`position`, `animeRef.internalId`, `title`), solo dell'utente.

## UI

- Nuova voce di navigazione **Collezioni** (`/collections`): elenco con tipo/visibilità/versione, eliminazione, modulo di creazione per collezioni manuali o dinamiche (sorgente, criterio, generi, stato, preferiti, anni, formato, provider, tag/spoiler).
- Dettaglio (`/collections/[id]`): per le manuali ricerca nel catalogo per aggiungere anime, elenco con posizione, pulsanti accessibili «↑ Su»/«↓ Giù» con etichette `aria-label`, trascinamento HTML5, rimozione; per le dinamiche risultati paginati con ambito, totale e «Carica altri risultati»; eliminazione con conferma inline.
- Messaggi di conflitto versione (`409`) leggibili e invito a ricaricare.

## Test

- `backend/tests/test_collections.py`: CRUD manuale/dinamica, validazione nome/tipo/visibilità/campi extra, aggiunta/duplicati/anime inesistente, riordino con posizioni e versione, 409 con `currentVersion`, permutazioni non valide, rimozione con compattazione, isolamento tra utenti, CSRF, indipendenza dell'ordine manuale dai voti, risultati dinamici (filtri, paginazione, cursore manomesso/altra collezione/versione cambiata), configurazioni non valide, sorgenti external/criterion, export.
- `backend/tests/test_concurrency.py::test_concurrent_collection_reorder_rejects_stale_version` (PostgreSQL reale): due riordini concorrenti sulla stessa versione → un solo successo, un `CollectionVersionConflictError`, posizioni 0..n-1 coerenti.
- E2E Playwright: creazione di una collezione manuale «Top E2E», aggiunta di due anime tramite ricerca, riordino con «Sposta su», verifica versione e ordine; axe e navigazione da tastiera verdi anche su `/collections`; smoke mobile 360 px.
