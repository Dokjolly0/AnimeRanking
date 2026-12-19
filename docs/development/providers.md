# Provider dati: contratto, adapter e punteggi esterni

Implementazione del framework descritto in `plan.md` §14 e ADR-0006. **Il gate provider è ancora aperto**: nessuna fonte esterna è approvata né viene chiamata in produzione. Il framework permette di aggiungere un provider autorizzato senza cambiare dominio, API e UI; nel frattempo il catalogo manuale e `FakeProvider` (solo test/sviluppo) coprono lo sviluppo.

## Contratto (`apps/catalog/providers/base.py`)

- `ProviderCapabilities` (frozen dataclass): `search`, `genres`, `external_ratings`, `vote_counts`, `seasons`, `rankings`, `images`, `cache_allowed`.
- DTO: `SearchQuery`, `SearchPage`, `ProviderRating`, `RankingFilters`, `ProviderRankingPage`, `ProviderAnime`.
- Protocol `AnimeProvider` (runtime-checkable): `name`, `capabilities`, `search(query)`, `get_anime(external_id)`, `get_ranking(filters)` (quest'ultimo può restituire `None` se il provider non supporta ranking filtrati).
- I metadati mancanti sono `None`/stringa vuota, mai inventati; i DTO sono indipendenti dai modelli Django.

## Adapter disponibili

| Adapter | Uso | Capability principali | Rete |
|---|---|---|---|
| `ManualCatalogProvider` (`manual`) | Catalogo locale, fallback e test funzionali | search, generi; nessun voto esterno/ranking | Nessuna |
| `FakeProvider` (`fake`) | Test deterministici e sviluppo offline; fixture create dal progetto | search, generi, rating, ranking, seasons | Nessuna |
| Provider esterni | Solo dopo superamento del gate ADR-0006 | da definire nella matrice dati | Solo backend |

Registro `providers/registry.py`: `get_provider(name=None)` legge `settings.CATALOG_PROVIDER` (default `manual`), risolve il nome e solleva `ProviderNotConfigured` per nomi non registrati. `available_provider_names()` elenca gli adapter registrati. In `config/settings/prod.py` `CATALOG_PROVIDER=fake` è rifiutato all'avvio (`ImproperlyConfigured`). I provider esterni candidati (AniList, MyAnimeList API ufficiale, Kitsu, TMDB) vanno valutati nel gate e aggiunti solo dopo l'aggiornamento dell'ADR.

`ManualCatalogProvider` mappa i record `Anime(origin=MANUAL)` in `ProviderAnime` con `external_id="manual-{id}"`, generi ordinati per slug e `rating=None`; `get_ranking` restituisce `None`.

## Modelli di mapping e rating

- **`AnimeExternalRef`** (`anime_external_refs`): `anime` FK, `provider`, `external_id`, `source_url`, `fetched_at`, `expires_at`, timestamp. UQ `(provider, external_id)`. Il mapping è curato: non si fonde mai per solo titolo.
- **`ExternalRating`** (`external_ratings`): OneToOne su `AnimeExternalRef`; `raw_score`, `raw_scale_min`, `raw_scale_max`, `normalized_score` (0–10, due decimali), `vote_count`, `popularity`, `fetched_at`, `expires_at`. CHECK: `normalized_score` tra 0 e 10 o `NULL`, scala `max > min` quando entrambi presenti, `raw_score >= 0` o `NULL`. Dato mancante = `NULL`, mai 0.

Service (`apps/catalog/services.py`):

- `link_external_ref(anime=..., provider=..., external_id=..., source_url=...)`: crea/aggiorna il mapping; se l'`external_id` è già associato a un altro anime → `CatalogValidationError`; aggiorna `source_url` se fornito.
- `record_external_rating(ref, ProviderRating(...), fetched_at=None)`: calcola `normalized_score` se assente, salva/aggiorna l'unico snapshot (`update_or_create`) e aggiorna `fetched_at`/`expires_at` sul ref. `normalized_score` fuori 0–10 → `CatalogValidationError`.

Conversione (`apps/catalog/rating_utils.py`): `normalize_external_score(raw, min, max)` = `(raw - min) * 10 / (max - min)` arrotondato a due decimali (`ROUND_HALF_UP`). Esempi: 87 su 0–100 → 8.70; 4.5 su 0–5 → 9.00; dato mancante → `None`. Valori/scale non validi → `RatingConversionError`.

## API: voto esterno nel dettaglio

`GET /api/v1/anime/{id}` include `externalRating`:

```json
{
  "provider": "fake",
  "score": 8.7,
  "voteCount": 1200,
  "popularity": 500.0,
  "sourceUrl": "https://example.invalid/fake-romance-1",
  "fetchedAt": "2026-12-19T12:00:00Z",
  "expiresAt": "2026-12-20T12:00:00Z"
}
```

Se non esiste un rating con `normalized_score` valorizzato, `externalRating` è `null` (la UI mostra "Non disponibile dalla fonte", mai 0). Gli snapshot vengono letti solo dal DB/backend: il frontend non chiama mai i provider.

## Cosa resta da fare per il provider esterno

1. Chiudere il gate ADR-0006 con un provider autorizzato, matrice dati per campo (utilizzabile/memorizzabile/TTL/attribuzione/link) e data di decisione.
2. Implementare l'adapter specifico (httpx, timeout, Retry-After, backoff, cache secondo policy) e registrarlo solo dopo approvazione.
3. Aggiungere il sync on-demand e i test con mock HTTP; nessuna chiamata di rete nei test di base.

Lo stato aperto del gate è un rischio registrato: il fallback manuale consente di usare l'app, ma la componente esterna della v0.1 non va dichiarata conclusa finché non esiste una fonte lecita integrata.

## Test (`backend/tests/test_providers.py`)

- Conversione punteggi (scale 0–100, 0–5, 0–10, mancanti, scale/valori invalidi).
- `FakeProvider` deterministico, capability, ricerca, dettaglio, ranking con filtri e fixture personalizzate.
- `ManualCatalogProvider` su record manuali: mapping `manual-{id}`, generi, nessun rating/ranking.
- Registry: default `manual`, override `fake`, provider sconosciuto → `ProviderNotConfigured`.
- `link_external_ref`/`record_external_rating`: idempotenza mapping, conflitto su altro anime, snapshot unico aggiornato, dato mancante `None`, normalizzato fuori range rifiutato.
- API dettaglio: `externalRating` popolato dal mapping, `null` senza rating o con rating senza punteggio.
