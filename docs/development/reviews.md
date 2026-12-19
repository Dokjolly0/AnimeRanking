# Recensioni (v0.2)

Implementazione di `plan.md` §8.4 (REV-01): recensione separata dalla nota privata, modificabile, con etichetta spoiler e visibilità.

## Modello

- `apps.ratings.Review` (`reviews`): OneToOne su `library.UserAnime` (CASCADE, una recensione per record personale), `body` testo semplice, `spoiler` (default `False`), `visibility` (`PRIVATE` default / `FRIENDS` / `PUBLIC`), `created_at`, `updated_at`.
- Le recensioni sono dati personali: non sono registrate in Django Admin. La visibilità diversa da `PRIVATE` viene **memorizzata ma non esposta ad altri** finché non saranno attivi profili/amicizie e i relativi test di privacy (v0.4). Nessun HTML viene interpretato: il testo è reso come semplice stringa UTF-8 (React lo escaping automaticamente).

## API

| Metodo e percorso | Descrizione |
| --- | --- |
| `GET /api/v1/library/{animeId}/review` | Recensione del proprio record `{body, spoiler, visibility, createdAt, updatedAt}`; 404 se assente o record non proprio. |
| `PUT /api/v1/library/{animeId}/review` | Crea/aggiorna `{body, spoiler?, visibility?}`; body obbligatorio, normalizzato `\r\n`→`\n` e trim, max 10.000 caratteri; visibilità fuori enum → 400; 404 se il record non è proprio. |
| `DELETE /api/v1/library/{animeId}/review` | Elimina la recensione (204); 404 se assente; il record personale resta. |

La nota privata (`privateNote` del tracker) e la recensione sono campi indipendenti: modificare l'una non altera l'altra. Tutte le mutazioni richiedono sessione e CSRF; campi extra rifiutati dallo schema.

## Export JSON

Ogni entry dell'export include `review`: `null` oppure `{body, spoiler, visibility, createdAt, updatedAt}`. Solo le proprie recensioni; nessun testo altrui.

## UI

Nella scheda anime, nella colonna della libreria, card «Recensione» con textarea (id `review-body`), checkbox «Contiene spoiler», select «Visibilità recensione» (Privata/Amici/Pubblica), pulsanti «Salva recensione» e «Elimina recensione» (se esiste) e stato corrente con badge testuale «contiene spoiler»; messaggi di stato/errore tramite le regioni `role="status"`/`role="alert"`.

## Test

- `backend/tests/test_reviews.py`: CRUD, default PRIVATE, normalizzazione newline, spoiler/visibilità, nota privata separata, validazione body vuoto/lungo/visibilità/extra, CSRF, isolamento tra utenti anche sullo stesso anime, record personale preservato dopo eliminazione, export solo proprio e `review: null` se assente.
- E2E Playwright: salvataggio recensione con spoiler e visibilità Amici dalla scheda, verifica del messaggio di stato e dei campi `review` nell'export JSON scaricato.
