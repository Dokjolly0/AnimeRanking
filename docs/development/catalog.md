# Catalogo manuale, ricerca e aggiunta rapida (v0.1)

App Django `apps.catalog`: generi, anime, titoli normalizzati e ricerca. In questa fase il catalogo è **manuale** (`FakeProvider`/provider esterni saranno introdotti nel task provider); il proprietario può aggiungere rapidamente un anime mancante dall'API/UI senza passare da Django Admin.

## Modelli (`apps/catalog/models.py`)

- **`Genre`** (`genres`): `slug` unico, `display_name`; ordinamento per nome visualizzato. Generi comuni precaricati dalla migration `0002_seed_genres` (action, adventure, comedy, drama, fantasy, romance, slice-of-life, supernatural, mystery, psychological, sci-fi, sports, music, horror, thriller, mecha, school, isekai, historical).
- **`Anime`** (`anime`): `origin` (`MANUAL`/`PROVIDER`, default `MANUAL`), `title_display`, `title_original`, `synopsis`, `cover_url`, `format` (`TV/MOVIE/OVA/ONA/SPECIAL/OTHER/UNKNOWN`), `release_status` (`AIRING/FINISHED/ANNOUNCED/OTHER/UNKNOWN`), `start_date`, `end_date`, `episode_count`, `duration_minutes`, `adult_content`, M2M `genres`, timestamp. CHECK: date coerenti, episodi/durata ≥ 1 quando presenti; indice `(format, start_date)`.
- **`AnimeTitle`** (`anime_titles`): `anime`, `kind` (`DISPLAY`, `ORIGINAL`, `ENGLISH`, `ROMANIZED`, `SYNONYM`), `locale`, `title`, `normalized_title` (indicizzato). UQ `(anime, kind, normalized_title)`.

## Normalizzazione titoli (`normalization.normalize_title`)

Regole documentate in `plan.md` §15.5 e testate: NFC + case folding; rimozione di accenti/diacritici dalle lettere latine (`Éclair` → `eclair`), mantenendo intatti kana/kanji; punteggiatura/simboli sostituiti da spazio; spazi compressi e trim. Esempi: `"  Kaguya-sama: Love Is War!! "` → `"kaguya sama love is war"`, `"五等分の花嫁"` → `"五等分の花嫁"`.

La ricerca usa `titles__normalized_title__contains` sulla query normalizzata: è insensibile a maiuscole, accenti e punteggiatura. L'indice trigram PostgreSQL (`pg_trgm`) e le ottimizzazioni avanzate sono rimandati come da piano.

## Aggiunta rapida di un anime mancante

Service `apps.catalog.services.create_manual_anime(actor=..., ...)`:

- richiede attore attivo e `actor.is_superuser` oppure permesso nativo `catalog.add_anime` (legato al modello `Anime`); altrimenti `CatalogPermissionError`;
- valida titolo, lunghezze, formato/stato, date coerenti, episodi/durata ≥ 1 e generi esistenti (`CatalogValidationError`);
- in transazione crea `Anime(origin=MANUAL)`, i titoli `AnimeTitle` normalizzati (DISPLAY, ORIGINAL se presente, SYNONYM dalle alternative, con deduplica per kind+normalized) e associa i generi;
- non scarica copertine né dati da URL esterni.

API (autenticazione `SessionAuth` + CSRF; risposta camelCase):

```http
POST /api/v1/anime
Content-Type: application/json
X-CSRFToken: <token>

{
  "titleDisplay": "Kaguya-sama: Love Is War",
  "titleOriginal": "かぐや様は告らせたい",
  "alternativeTitles": ["Kaguya-sama wa Kokurasetai"],
  "format": "TV",
  "releaseStatus": "FINISHED",
  "startDate": "2019-01-12",
  "episodeCount": 12,
  "durationMinutes": 24,
  "genreSlugs": ["romance", "comedy"],
  "synopsis": "Una commedia romantica.",
  "coverUrl": "https://example.com/cover.jpg"
}
```

- `201` con dettaglio completo (`id`, `origin`, `titleDisplay`, `genres: [{slug, displayName}]`, `titles`, ...).
- `403` per utenti autenticati senza permesso; `401` senza sessione; `422` per input non valido/campi extra (es. `origin` non è accettato dal client); `400` per generi sconosciuti o date incoerenti.
- `coverUrl` accetta solo URL `http/https` con host; nessun fetch lato server.

## Ricerca e dettaglio

```http
GET /api/v1/anime/genres
GET /api/v1/anime/search?q=anime&limit=20&cursor=<firmato>
```

- `GET /api/v1/anime/genres`: elenco dei generi del catalogo (`[{slug, displayName}]`) ordinato per nome visualizzato; login obbligatorio (`401` senza sessione). Usato dal form di aggiunta rapida e dai filtri ranking.

- Login obbligatorio (`401` senza sessione). Query normalizzata; se lunga meno di 2 caratteri restituisce lista vuota.
- Risposta: `{ "items": [...], "total": N, "nextCursor": "..." | null }`; ordinamento keyset per `id`.
- Paginazione con **cursore firmato** (`api/cursor.py`, `django.core.signing`, salt `catalog.search`; payload `{v, sort, q, after}`): firma/payload alterati, cursore scaduto o query diversa → `400` con envelope `{"error": {"code": "INVALID_CURSOR", "message": "...", "requestId": "..."}}`.
- `GET /api/v1/anime/{id}`: dettaglio con sinossi, date, durata, titoli e generi; `404` se assente, `401` senza sessione.

## Gestione errori

`api/errors.py` + handler registrato in `api/v1.py`: gli `HttpError` di Django Ninja vengono resi con l'envelope comune `{"error": {"code", "message", "requestId", "details"?}}`; il campo `code` stabile può essere passato nel dettaglio dell'eccezione (es. `INVALID_CURSOR`).

## Django Admin

`AnimeAdmin` (con inline `AnimeTitleInline`, `filter_horizontal` sui generi, ricerca anche su titoli normalizzati) e `GenreAdmin` sono registrati sul custom `AdminSite` protetto da MFA. In v0.1 il percorso rapido consigliato resta l'API/UI; l'admin è disponibile per correzioni e gestione generi.

## Test (`backend/tests/test_catalog.py`)

- Normalizzazione titoli (punteggiatura, accenti, kana/kanji, vuoti) e generi seed.
- Cursore firmato: round-trip, manomissione, salt errato.
- Service: creazione record manuale con titoli normalizzati/generi; permessi; validazioni (titolo, generi, date, episodi).
- API quick-add: `201` proprietario con contratto camelCase; `403` utente normale; `401` anonimo; `400/422` campi extra e input non validi.
- API ricerca/dettaglio: `401` anonimo, paginazione con cursore firmato, cursore manomesso/riuso con query diversa → `400 INVALID_CURSOR` con envelope, ricerca normalizzata, query corta, dettaglio e `404`.
- Registrazione modelli sul custom AdminSite.
