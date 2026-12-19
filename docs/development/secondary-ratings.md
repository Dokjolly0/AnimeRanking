# Valutazioni secondarie (v0.2)

Implementazione di `plan.md` §8.2 per i criteri di valutazione secondaria.

## Modello

- `apps.ratings.RatingCriterion` (`rating_criteria`): `key` univoco, `label`, `active`; criteri di sistema seminati dalla migrazione `ratings.0002_seed_criteria` nell'ordine: `plot` (Trama), `characters` (Personaggi), `animation` (Animazione), `soundtrack` (Colonna sonora), `emotional_impact` (Coinvolgimento emotivo), `romance_relationship` (Sviluppo della relazione romantica), `ending` (Finale).
- `apps.ratings.UserAnimeRating` (`user_anime_ratings`): FK `user_anime` (CASCADE), FK `criterion` (PROTECT), `score_tenths` con CHECK 10..100; UQ(`user_anime`, `criterion`). Nessun dato personale è registrato in Django Admin (solo `RatingCriterion` è redatto lì).

## Regole di dominio (`apps/ratings/services.py`)

- Tutti i criteri sono facoltativi e usano la stessa scala 1,0–10,0 del voto personale, salvata in decimi interi; input accettato come decimale, stringa con virgola o punto, `null`/stringa vuota per rimuovere. Valori fuori scala, con più di un decimale o booleani → 400 `VALIDATION_ERROR`; nessuna scrittura parziale (transazione con lock sul record `user_anime`).
- **Applicabilità:** `romance_relationship` è applicabile solo se l'anime ha genere `romance` oppure (da v0.2 tag) un tag personale pertinente il cui nome normalizzato contiene `romance`/`romant`; in scrittura su titoli non applicabili → 400. `ending` è applicabile a qualunque titolo presente nella propria libreria (la recensione con etichetta spoiler è gestita a parte).
- **Media:** `averageScore = round_half_up(somma decimi / numero criteri compilati / 10, 2)`; `compiledCount` è il numero di criteri compilati. La media non sovrascrive mai `user_anime.score_tenths`.
- I criteri letti/accettati sono solo quelli `active=True`; un criterio disattivato non compare più nelle letture né è accettato in scrittura.

## API

| Metodo e percorso | Descrizione |
| --- | --- |
| `GET /api/v1/rating-criteria` | Elenco criteri attivi `{key, label}` (login). |
| `GET /api/v1/library/{animeId}/secondary-ratings` | Valori dell'utente per quel record: `items[{criterionKey,label,applicable,score}]`, `averageScore`, `compiledCount` (404 se il record non è suo). |
| `PUT /api/v1/library/{animeId}/secondary-ratings` | Aggiornamento parziale `{"scores": {"plot": 8.0, "characters": "9,5", "soundtrack": null}}`; `null`/vuoto cancella; ritorna lo stesso schema della GET. |

## Ranking per criterio

`GET /api/v1/rankings?source=criterion&criterion=plot` estende il ranking con universo = propri record con quel criterio compilato, ordinati per voto del criterio decrescente, poi titolo normalizzato e ID. Filtri comuni (generi AND/OR, stato, preferito, anno, formato) applicati prima della paginazione; `scope = "my-criterion:<key>"`; ogni item espone `criterionKey`, `criterionScore` e l'eventuale `personalScore`; la risposta include `criterionKey`/`criterionLabel`. Il cursore firmato lega anche `criterion` (riuso con criterio o filtri diversi → 400 `INVALID_CURSOR`). `criterion` senza `source=criterion` → 400 `VALIDATION_ERROR`; criterio mancante/sconosciuto/inattivo → 400. Il ranking non usa mai voti di altri utenti.

## UI

- **Scheda anime (`/anime/[id]`):** card «Valutazioni secondarie» con input per ogni criterio applicabile, indicazione dei criteri non applicabili, media criteri e pulsante «Salva valutazioni secondarie»; visibile solo se il titolo è in libreria.
- **Ranking (`/rankings`):** sorgente «Criterio secondario (v0.2)» con select del criterio, titolo «Ranking per criterio: …», ambito `my-criterion:<key>`, punteggio del criterio e voto personale a confronto.

## Test

- `backend/tests/test_secondary_ratings.py`: seed/ordine criteri, autenticazione, media 8,83 su 8,0/9,5/9,0, indipendenza dal voto principale, aggiornamento parziale/cancellazione, validazione scala/booleani/criterio ignoto/inattivo/campi extra/CSRF, applicabilità Romance, isolamento tra utenti, ranking per criterio (ordinamento, tie-break, filtri, paginazione, cursore manomesso o riusato).
- E2E Playwright: salvataggio di Trama 8,5 e Personaggi 9,0 sulla scheda, media «8,75 (2)», voto principale invariato; ranking per criterio Trama con ambito dichiarato e voto personale.
- `axe` continua a passare sulla scheda e sul ranking aggiornati.
