# Statistiche avanzate e attività (v0.3)

Implementazione di `plan.md` §10.2 (STAT-01) e delle metriche avanzate di `GET /api/v1/stats/me`, con pagina `/stats`.

## Eventi di attività (`user_activity`)

- `apps.library.UserActivity`: `user` (CASCADE), `anime` (SET_NULL, opzionale), `event_type` (`CREATED`, `STATUS_CHANGED`, `PROGRESS_INCREMENTED`, `DELETED`), `payload_minimal` (solo stato/progresso, mai note, voti o testi), `created_at`; indice `(user, created_at)`.
- Registrati dai service transazionali del tracker: creazione record (con `status`), cambio stato (`from`/`to`), `+1` idempotente (solo quando incrementa davvero), eliminazione. Nessun dato personale sensibile nel payload.
- **Retention e pulizia:** comando `python manage.py cleanup_user_activity [--retention-days 730]` (minimo 30 giorni; default 730 ≈ 24 mesi). Eseguibile da cron dell'host come gli altri cleanup. Gli eventi oltre retention vengono eliminati; le statistiche correnti restano derivabili dai record `user_anime` (le metriche mensili coprono solo gli eventi conservati).

## Metriche e API

`GET /api/v1/stats/me` mantiene i campi v0.1 (`counts`, `episodesWatched`, `estimatedMinutes`, `entriesWithoutDuration`, `averageScore`, `scoreDistribution`, `genrePreferences`) e aggiunge:

| Campo | Definizione |
| --- | --- |
| `timezone` | Timezone IANA effettiva dell'utente (`accounts.User.timezone`), fallback `UTC` se non valida. |
| `qualifiedGenrePreferences` | Sottoinsieme di `genrePreferences` con almeno 3 titoli valutati (media decrescente, poi nome/slug); un titolo multigenere contribuisce a ciascun genere. |
| `mostWatchedGenre` | `{genre, completedCount}`: genere con più titoli `COMPLETED` (tie-break nome/slug) o `null`. |
| `communityComparison` | `{comparedCount, aboveCount, belowCount, equalCount, averageDifference, items}`: per titoli con voto personale e voto esterno (primo snapshot con `normalizedScore`), differenza = personale − esterno arrotondata half-up a 2 decimali; `items` ordinati per differenza decrescente, titolo, ID; `externalProvider` incluso. Nessun voto inventato: titoli senza voto esterno esclusi. |
| `monthlyActivity` | 12 bucket mensili consecutivi (`YYYY-MM`) che terminano nel mese corrente **nel fuso dell'utente**: `completions` = eventi `STATUS_CHANGED` con `to=COMPLETED` + `CREATED` con `status=COMPLETED`; `statusChanges` = eventi `STATUS_CHANGED`. I confini di mese usano `ZoneInfo` dell'utente, non UTC del server. |
| `averageCompletionDays` | Media (half-up 2 decimali) di `completed_on − started_on` in giorni per i record con entrambe le date valide; `null` se nessun campione; `completionSamples` = numero campioni. |
| `completionSamples` | Numero di record con entrambe le date usati per la media. |

Con i cicli di visione tracciati (`watch_cycles`, v0.3), `episodesWatched` e `estimatedMinutes` sono la somma dei progressi di **tutti i cicli** del record (inclusi i rewatch); per dati legacy senza righe ciclo si usa il progresso corrente. Il tempo stimato resta `progresso complessivo × durata nota`; i titoli senza durata sono esclusi e conteggiati in `entriesWithoutDuration` se il progresso complessivo è > 0. Tutti i calcoli sono eseguiti dal backend sui soli dati dell'utente; nessun dato di altri utenti entra in statistiche o confronti.

## UI (`/stats`)

Nuova voce di navigazione «Statistiche» con pagina `/stats`: riepilogo (titoli/stati, episodi visti, tempo stimato con nota sui titoli senza durata, voto medio, genere più visto, tempo medio di completamento con campioni), distribuzione dei voti con barre, generi preferiti qualificati (>=3 valutati) con dettaglio espandibile di tutti i generi, tabella accessibile degli ultimi 12 mesi (completamenti e cambi di stato con legenda non veicolata dal solo colore), confronto con la community esterna (conteggi, differenza media, elenco con differenza firmata) e stati vuoti esplicativi. Skeleton, errore recuperabile e `401 → /login`.

## Test

- `backend/tests/test_stats_advanced.py`: metriche aggregate e generi qualificati, genere più visto, confronto community (sopra/sotto/pari, media, ordinamento, provider), tempo medio di completamento e campioni, isolamento tra utenti, `effective_timezone` con fallback UTC; attività mensile su 12 mesi con boundary 30/11 23:30 UTC → dicembre a Roma e novembre a UTC (monkeypatch di `timezone.now`), esclusione eventi fuori finestra, cleanup con retention minima e conteggio eliminati.
- `backend/tests/test_dashboard_stats.py` esistente resta verde (campi v0.1 invariati).
- E2E Playwright: `/stats` nell'owner flow (valori aggregati, confronto community con `+1,0`, tabella attività mensile), nella suite axe e nello smoke mobile 360 px senza overflow.
