# Dashboard e statistiche personali di base (v0.1)

App `apps.stats` (`services.py`) e router `api/dashboard.py`, `api/stats.py`. Entrambi richiedono sessione valida (`SessionAuth`; `401` senza sessione) e calcolano tutto lato backend sui soli record dell'utente autenticato. Risposte camelCase.

## `GET /api/v1/dashboard`

Risposta (`DashboardResponse`):

```json
{
  "counts": {
    "planning": 2, "watching": 2, "completed": 2, "paused": 1, "dropped": 1,
    "favorites": 1, "rated": 4, "total": 8
  },
  "averageScore": 8.5,
  "watching": [ /* LibraryItemOut */ ],
  "watchlistNext": [ /* LibraryItemOut */ ],
  "topByFavoriteGenre": {
    "genre": { "slug": "romance", "displayName": "Romance" },
    "averageScore": 9.0,
    "ratedCount": 3,
    "items": [
      { "rank": 1, "animeId": 1, "title": "Romance Uno", "score": 9.5 }
    ]
  }
}
```

- **Conteggi:** per ciascuno stato (`PLANNING`, `WATCHING`, `COMPLETED`, `PAUSED`, `DROPPED`), più `favorites`, `rated` (voti non null), `total`.
- **`averageScore`:** media dei soli voti personali non null (in decimi → decimale 1–10, arrotondata a 2 decimali); `null` se nessun voto.
- **`watching`:** fino a 5 record in stato `WATCHING`, ordinati per `-updated_at, -id`, con lo stesso formato `LibraryItemOut` della libreria (campi tracking + `anime` annidato con generi).
- **`watchlistNext`:** fino a 5 record `PLANNING` ordinati per priorità (`HIGH`, `NORMAL`, `LOW`), poi `-updated_at, -id`.
- **`topByFavoriteGenre`:** genere con media voti personali più alta tra quelli con **almeno 3 titoli valutati** (soglia `TOP_GENRE_MIN_RATED = 3`, per non enfatizzare campioni minimi); `items` = primi 5 titoli valutati del genere ordinati per voto decrescente, titolo (casefold), `anime_id`. Se nessun genere raggiunge 3 titoli valutati → `null`.

## `GET /api/v1/stats/me`

Risposta (`StatsResponse`):

- **`counts`:** conteggi per stato + `favorites` + `total` (senza `rated`, già presente in `scoreDistribution`/`averageScore`).
- **`episodesWatched`:** somma di `progress` su tutti i record correnti (i rewatch non tracciati non sono inclusi in v0.1).
- **`estimatedMinutes`:** somma di `progress × anime.duration_minutes` dove la durata è nota; è una stima.
- **`entriesWithoutDuration`:** numero di record con `progress > 0` e durata dell'anime non nota (esclusi dalla stima, non trattati come zero silenziosamente).
- **`averageScore`:** media dei voti personali non null (2 decimali) o `null`.
- **`scoreDistribution`:** istogramma `[{score, count}]` ordinato per voto decrescente; include solo i voti presenti (valori mancanti esclusi, mai 0).
- **`genrePreferences`:** per ogni genere con almeno un titolo valutato: `{genre, ratedCount, averageScore}` ordinato per media decrescente, nome genere, slug. Un titolo multigenere contribuisce a ciascun genere; le medie non vanno sommate tra generi.

Tutti i calcoli sono derivati dalle righe `UserAnime` dell'utente: un utente senza dati riceve conteggi a zero, `averageScore: null`, liste vuote, `scoreDistribution: []`, `genrePreferences: []`.

## Test (`backend/tests/test_dashboard_stats.py`)

- `401` senza sessione per entrambi gli endpoint.
- Dashboard: conteggi completi, media 8.5, lista `watching` ordinata per `updated_at` con `anime` annidato, `watchlistNext` per priorità, top genere Romance (3 valutati, media 9.0, item ordinati 9.5/9.0/8.5).
- Statistiche: conteggi, 28 episodi, 624 minuti stimati, 1 record senza durata, istogramma voti, preferenze generi (comedy 9.5, romance 9.0×3, drama 8.5, action 7.0).
- Isolamento: utente senza dati → tutto vuoto/zero/null; top genere `null` con meno di 3 titoli valutati.
