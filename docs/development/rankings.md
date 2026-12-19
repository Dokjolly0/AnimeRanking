# Ranking

> v0.2/v0.3 estendono le sorgenti con `source=criterion` (vedi [`secondary-ratings.md`](secondary-ratings.md)), `source=difference` e `source=hidden-gems` (vedi [`rankings-community-sources.md`](rankings-community-sources.md)), oltre ai filtri tag/spoiler di [`personal-tags.md`](personal-tags.md). (v0.1)

App logica `apps.rankings` + router `api/rankings.py`: classifiche **personali** e **esterne** (dagli snapshot `ExternalRating` presenti nel catalogo locale), generali o filtrate per genere, con filtri combinabili, ordinamento stabile, paginazione con cursore firmato e scope dichiarato.

## Endpoint

```http
GET /api/v1/rankings?source=personal&genres=romance,comedy&genreMode=all&status=COMPLETED&yearFrom=2020&limit=20
```

Autenticazione obbligatoria (`SessionAuth`; `401` senza sessione). Query params supportati:

| Parametro | Valori | Note |
|---|---|---|
| `source` | `personal` \| `external` | altre sorgenti (es. `friends`) non supportate in v0.1 → `400 VALIDATION_ERROR` |
| `genres` | slug separati da virgola | slug sconosciuto → `400 VALIDATION_ERROR`; duplicati rimossi |
| `genreMode` | `all` (AND, default) \| `any` (OR) | `any` fa `DISTINCT` per non duplicare titoli con più generi |
| `status` | `PLANNING`/`WATCHING`/`COMPLETED`/`PAUSED`/`DROPPED` | stato personale dell'utente; per `external` limita l'universo ai titoli con quello stato nella libreria dell'utente |
| `favorite` | `true`/`false` | filtro sui preferiti personali (anche per `external` tramite `Exists(UserAnime)`) |
| `yearFrom`, `yearTo` | 1900–2100 | su `start_date` dell'anime; `yearFrom > yearTo` → `400` |
| `format` | `TV`/`MOVIE`/`OVA`/`ONA`/`SPECIAL`/`OTHER`/`UNKNOWN` | formato del catalogo |
| `provider` | stringa | solo `external`: filtra `ref.provider` |
| `limit` | 1–50, default 20 | fuori intervallo → `422` |
| `cursor` | cursore firmato della pagina precedente | vedi sotto |

Risposta (`RankingResponse`, camelCase):

```json
{
  "source": "personal",
  "scope": "my-rated-anime",
  "scoreScale": { "min": 1, "max": 10 },
  "updatedAt": "2026-12-19T12:00:00Z",
  "items": [
    {
      "animeId": 1,
      "rank": 1,
      "title": "Titolo A",
      "titleOriginal": "",
      "format": "TV",
      "startDate": "2021-01-01",
      "personalScore": 9.5,
      "externalScore": null,
      "externalProvider": null,
      "externalVoteCount": null
    }
  ],
  "total": 4,
  "nextCursor": null
}
```

## Sorgenti e scope

- **`personal`**: universo = record `UserAnime` dell'utente con `score_tenths` non nullo, filtrati; score = voto personale. `scope = "my-rated-anime"`.Un titolo senza voto personale è escluso dal ranking (non equivale a 0).
- **`external`**: universo = righe `ExternalRating` con `normalized_score` non null (snapshot presente nel catalogo locale; nessuna chiamata di rete al momento della richiesta). `scope = "external-snapshots:local-catalog"` oppure `"external-snapshots:provider=<provider>"` se filtrato. Voti nulli/mancanti esclusi e mai mostrati come 0. Il ranking esterno è veritiero rispetto a questo sottoinsieme: non viene chiamato "intero catalogo del provider" finché il provider esterno non sarà integrato e il gate chiuso.
- Per `personal` gli item espongono `personalScore`; per `external` espongono `externalScore`, `externalProvider`, `externalVoteCount` (e `personalScore: null`). I due campi non si sovrascrivono mai.

## Ordinamento e tie-break (`apps/rankings/services.py`)

1. Filtri applicati prima del conteggio e della paginazione.
2. Score decrescente senza arrotondamenti prima del confronto (personal: intero `score_tenths`; external: `Decimal normalized_score`).
3. Spareggi stabili:
   - **personale:** titolo normalizzato crescente (stessa `normalize_title` del catalogo, da `AnimeTitle` DISPLAY con fallback `title_display`) poi `anime_id` crescente.
   - **esterno:** `vote_count` decrescente (assente = `-1`, quindi in coda), poi titolo normalizzato crescente, poi `anime_id` crescente.
4. Posizioni sequenziali (1, 2, 3…) anche a parità di punteggio; la posizione è calcolata dopo i filtri (es. #1 Romance non è necessariamente #1 globale).
5. Anche con `genreMode=any` i titoli non vengono duplicati (`distinct`).

## Paginazione e cursore firmato

- Cursore keyset firmato (`api/cursor.py`, salt `rankings`) con payload:
  - personale: `{v, source, filters, offset, score_tenths, title_key, anime_id}`;
  - esterno: `{v, source, filters, offset, normalized_score, vote_key, title_key, anime_id}`.
- `filters` è l'impronta canonica di tutti i filtri (sorgente, generi, modalità, stato, preferiti, anni, formato, provider): riusare un cursore con filtri o sorgente diversi, o modificarlo, produce `400 INVALID_CURSOR` (envelope `{"error": {"code", "message", "requestId"}}`). `offset` serve solo a proseguire la numerazione `rank` tra le pagine; la query filtra per chiave (keyset), non per offset.
- Condizione keyset personale: `score < s` OR `(score = s AND title > t)` OR `(score = s AND title = t AND anime_id > id)`.
- Condizione keyset esterno: `score < s` OR `(score = s AND vote_key < v)` OR `(score = s AND vote_key = v AND title > t)` OR `(score = s AND vote_key = v AND title = t AND anime_id > id)`.
- `total` è il numero di risultati filtrati prima della pagina corrente; `nextCursor` è `null` nell'ultima pagina.

## Note su performance e limiti v0.1

- Si usano indici di base esistenti (`user_anime(user, score_tenths)`, `start_date`, FK); nessun indice composito o tuning `EXPLAIN` preventivo (rimandato come da piano).
- Per l'ordinamento alfabetico si usa il titolo normalizzato già calcolato in `AnimeTitle` (subquery con fallback); nessuna collation locale del server.
- Amici, community interna, differenza sopra/sotto community, hidden gems e ranking manuali non fanno parte della v0.1 (v0.3/v0.5).

## Test (`backend/tests/test_rankings.py`)

- Dataset di esempio: 4 titoli con generi, anni, formati, voti personali (9,5/9,4/9,2/8,8), voti esterni (85/89/90/93 su 100), conteggi voti e stati.
- **Personale:** `401` anonimo; ordine generale A, D, C, B; scope; `scoreScale`; isolamento tra utenti; genere singolo; AND `romance,comedy` → A, C; OR `romance,fantasy` → A, D, C, B senza duplicati; OR `romance,comedy`; filtri formato, `yearFrom`, `yearTo`, `status`, `favorite` e combinazioni.
- **Esterno:** ordine D, C, B, A; scope; valori `externalScore`/`externalVoteCount`/`externalProvider`; filtro genere, provider (`scope` cambia), provider senza risultati, stato, formato.
- **Tie-break:** stesso voto personale → titolo normalizzato; stesso score esterno → `vote_count` decrescente e poi titolo normalizzato.
- **Paginazione:** pagine personali da 2 con rank 1–2 e 3–4, `total` invariato; pagine esterne da 1 con rank contigui; cursore manomesso, filtro diverso, sorgente diversa → `400 INVALID_CURSOR`; `genreMode` non valido, genere sconosciuto, anni invertiti, sorgente non supportata, formato non valido, `yearFrom` non numerico → `400/422`; `limit=100` → `422`.
