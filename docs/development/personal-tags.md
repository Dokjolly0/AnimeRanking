# Tag personali e filtri spoiler (v0.2)

Implementazione di `plan.md` §10.1 (tag privati, etichetta spoiler, filtri in libreria e ranking).

## Modello

- `apps.tags.PersonalTag` (`personal_tags`): `user`, `name`, `normalized_name` (normalizzazione condivisa `normalize_title`), `color` opzionale `#RRGGBB`, `spoiler` (default `False`), `created_at`; UQ(`user`, `normalized_name`). Nome obbligatorio, massimo 60 caratteri; duplicati dopo normalizzazione (es. «Slow Burn» / «slow-burn») → 400.
- `apps.tags.UserAnimeTag` (`user_anime_tags`): FK `user_anime` (CASCADE), FK `personal_tag` (CASCADE), UQ(coppia). L'appartenenza allo stesso owner è verificata nel service transazionale con lock sul record `user_anime`: non è possibile assegnare tag di altri utenti (404 neutro).
- I tag sono **privati** (non registrati in Django Admin, inclusi nell'export solo per i propri record). L'eliminazione di un tag o di un record personale elimina solo le righe di appartenenza, mai gli anime del catalogo.

## API

| Metodo e percorso | Descrizione |
| --- | --- |
| `GET /api/v1/tags` | Tag dell'utente autenticato, ordinati per nome normalizzato. |
| `POST /api/v1/tags` | Crea `{name, color?, spoiler?}` → 201. |
| `PATCH /api/v1/tags/{tagId}` | Aggiorna nome/colore/spoiler (solo owner). |
| `DELETE /api/v1/tags/{tagId}` | Elimina il tag e le sue appartenenze (solo owner) → 204. |
| `GET /api/v1/library/{animeId}/tags` | Tag assegnati al proprio record (404 se il record non è proprio). |
| `PUT /api/v1/library/{animeId}/tags` | Sostituisce l'insieme: `{"tagIds": [1, 2]}`; ID di altri utenti/inesistenti → 404. |

Tutte le mutazioni richiedono sessione, CSRF e passano dal throttle DB-backed; campi extra rifiutati dallo schema.

## Filtri

Parametri comuni a libreria (`GET /api/v1/library`) e ranking (`GET /api/v1/rankings`, tutte le sorgenti):

- `tags=ID1,ID2` (max 20, solo tag dell'utente; tag altrui/inesistenti/ID non interi → 400 `VALIDATION_ERROR`);
- `tagMode=all|any` (default `all`: tutti i tag in AND; `any`: almeno uno in OR, senza duplicati);
- `spoilerTags=include|exclude|only` (default `include`): esclude i titoli con almeno un proprio tag spoiler, oppure mostra solo quelli.

I filtri entrano nella firma del cursore firmato: riutilizzare un cursore con tag/modalità/spoiler diversi → 400 `INVALID_CURSOR`. Nel ranking esterno i filtri tag si applicano tramite `EXISTS` sul record personale dell'utente; non usano mai record altrui.

## Interazione con le valutazioni secondarie

Il criterio `romance_relationship` è applicabile anche a un anime senza genere `romance` se il record personale ha un tag il cui nome normalizzato contiene `romance` o `romant` (es. «Relazione romantica»); rimuovendo il tag il criterio torna non applicabile (i voti già salvati restano finché non vengono cancellati esplicitamente).

## Export

L'export JSON (`/api/v1/me/export`) include per ogni entry `tags` (`id`, `name`, `color`, `spoiler`, `normalizedName`), `secondaryRatings` (`criterionKey`, `score`) e `secondaryRatingsAverage`; solo i propri dati.

## UI

- **Scheda anime:** card «Tag personali» con checkbox dei propri tag, badge testuale «Spoiler», eliminazione singolo tag con `aria-label`, form rapido «Nuovo tag» (nome, colore opzionale, checkbox Spoiler) che crea e assegna subito il tag al record, pulsante «Salva tag».
- **Le mie liste:** filtri per tag (checkbox), combinazione AND/OR, filtro tag spoiler; il reset azzera tutti i filtri.
- **Ranking:** gli stessi filtri tag/spoiler si applicano a personale, criterio ed esterno; i tag sono selezionati nella bozza e applicati con «Mostra ranking».
- **Export JSON:** include i nuovi campi (verificato dal test E2E del download).

## Test

- `backend/tests/test_tags.py`: CRUD, normalizzazione/duplicati, validazione colore/extra/CSRF, isolamento tra utenti (tag e record), sostituzione assegnazioni, eliminazione che preserva gli anime, criterio Romance reso applicabile dal tag, filtri AND/OR/spoiler senza duplicati, cursore incoerente, ranking personale/criterio/esterno, export solo dei propri tag e voti secondari.
- E2E: creazione del tag `slow burn` dalla scheda e verifica checkbox selezionata; filtro tag visibile in Le mie liste; axe resta verde sulle schermate aggiornate.
