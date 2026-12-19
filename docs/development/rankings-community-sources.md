# Ranking: differenza community e hidden gems (v0.3)

Implementazione di `plan.md` §8.3, §9.1 (RANK-06) e §10.3 come nuove sorgenti di `GET /api/v1/rankings` e delle collezioni dinamiche.

## Sorgente `difference` — sopra/sotto community

- **Universo:** titoli della propria libreria con voto personale (`score_tenths`) e uno snapshot esterno con `normalized_score` disponibile; se `provider` è indicato si considera solo quel provider (primo riferimento con punteggio). Titoli senza una delle due valutazioni sono **esclusi**, mai trattati come 0.
- **Score:** `differenza = voto personale − voto esterno`, quantizzata half-up a 2 decimali (es. 9,5 − 8,5 = +1,00; 8,8 − 8,9 = −0,10). Ordinamento: differenza decrescente, titolo normalizzato, ID; posizioni sequenziali 1..N. `scope` = `community-difference:local-catalog` oppure `community-difference:provider=<p>`. `scoreScale` = `{-10, 10}`. Ogni item espone `personalScore`, `externalScore`, `externalProvider`, `externalVoteCount`, `difference`.
- **Filtri specifici:** `differenceSign=all|above|below|equal` (alias `positive`→`above`, `negative`→`below`); `above` richiede strettamente > 0, `below` < 0, `equal` = 0 (filtro applicato prima della paginazione). Valido solo con `source=difference`.
- **Filtri comuni:** generi AND/OR, stato, preferito, anno, formato, `provider`, tag personali/tag spoiler. Cursore firmato con payload `{difference, title_key, anime_id, offset}` e firma legata a sorgente, filtri, `differenceSign`, provider e tag; manomissione/filtri incoerenti → 400 `INVALID_CURSOR`.
- È un confronto descrittivo, non una misura scientifica di qualità; i titoli senza voto esterno restano esclusi.

## Sorgente `hidden-gems`

- **Universo:** snapshot di `ExternalRating` nel catalogo locale (non l'intero catalogo del provider) con `normalized_score` non nullo e **basi statistiche sufficienti**: `vote_count` non nullo e ≥ `minVoteCount`, `popularity` non nulla e ≤ `maxPopularity`. I titoli senza popolarità o voti sono esclusi.
- **Soglie esplicite (parametri query):**
  - `minExternalScore` (0–10, default **8.0**);
  - `maxPopularity` (> 0, default **5000.0**);
  - `minVoteCount` (intero ≥ 0, default **100**).
  I parametri sono validi solo con `source=hidden-gems`; valori fuori range → 400/422. Le soglie effettive compaiono nello `scope`: `hidden-gems:local-catalog:minScore=…,maxPopularity=…,minVotes=…` (con `provider=<p>` se filtrato).
- **Score:** voto esterno normalizzato; tie-break: `vote_count` decrescente, titolo normalizzato, ID. Ogni item espone `externalScore`, `externalProvider`, `externalVoteCount`, `externalPopularity`; `scope` e `scoreScale` dichiarano limiti e scala.
- **Filtri comuni:** generi AND/OR, anno, formato, provider e — tramite `EXISTS` sul record personale dell'utente — stato, preferito, tag personali/spoiler. Cursore keyset firmato con `{normalized_score, vote_key, title_key, anime_id, offset}` legato anche alle soglie: cambiarle con un cursore vecchio → 400 `INVALID_CURSOR`.
- Nessun punteggio inventato o bayesiano: è un filtro esplicito su snapshot esterni esistenti.

## Collezioni dinamiche

`filterConfig` (`schemaVersion: 1`) accetta ora anche `source: "difference" | "hidden-gems"` con `differenceSign`, `minExternalScore`, `maxPopularity`, `minVoteCount` validati e normalizzati (default inclusi). La risoluzione `GET /api/v1/collections/{id}/results` usa gli stessi servizi, scope, punteggi e cursore firmato (legato a collezione, versione e hash configurazione); il cursore `difference` è gestito nel branch dedicato. Configurazioni incoerenti (es. `differenceSign=above` con sorgente personal, soglie con sorgente non hidden-gems, `maxPopularity=0`) → 400 `VALIDATION_ERROR`.

## UI

- **Ranking (`/rankings`):** nuove opzioni sorgente «Sopra/sotto community (differenza)» con select filtro differenza e «Hidden gems (voto alto, bassa popolarità)» con campi voto minimo, popolarità massima e voti minimi (default indicati); provider opzionale per entrambe. Punteggio differenza visualizzato con segno (`+1,0`, `−0,1`), meta con tuo voto/esterno/fonte/popolarità, titoli e stati vuoti dedicati.
- **Collezioni (`/collections`, `/collections/[id]`):** il builder dinamico espone le nuove sorgenti e soglie; il dettaglio mostra titolo, spiegazione dello scope, punteggi e nomi corretti per differenza/hidden gems.
- **Collezioni E2E:** il seed E2E include popolarità per gli snapshot `fake`; il flusso owner verifica ranking differenza (`+1,0`, tuo voto 9,5, esterno 8,5) e hidden gems (Romance E2E Due primo, popolarità 800).

## Test

- `backend/tests/test_ranking_community_sources.py`: differenza con valori decimali, esclusione voto mancante, `differenceSign` (above/below/equal e alias), provider, filtri comuni/tag, paginazione keyset, cursore manomesso/filtri/sorgente incoerenti, validazioni parametri, isolamento; hidden gems con soglie di default e personalizzate, esclusione di popolarità/voti mancanti e sotto soglia, filtri stato/preferito/tag/generi, provider, paginazione e cursore legato alle soglie; collezioni dinamiche per entrambe le sorgenti, cursori, configurazioni non valide.
- E2E Playwright: verifiche UI delle due nuove sorgenti nel flusso owner; axe e smoke mobile restano verdi.

## Nota su performance (PERF-01)

Non sono introdotti indici compositi o tuning `EXPLAIN`: il piano li rimanda a misurazioni su dati reali. La sorgente `difference` calcola la differenza sui record dell'utente con `prefetch_related` degli snapshot; `hidden-gems` usa query indicizzate sugli snapshot esistenti. Da rivalutare solo con dati reali e problemi misurati.
