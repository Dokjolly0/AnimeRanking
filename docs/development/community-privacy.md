# Privacy, amicizie, blocchi e profilo condiviso (v0.4)

Implementazione di `plan.md` §4, §11.1–11.2 (P2) e §5.1 per la condivisione privata tra utenti autenticati.

## Modelli (`apps/social`)

- **`PrivacySetting` (`privacy_settings`)** — OneToOne utente (`user` PK): `profile_visibility`, `ratings_visibility`, `lists_visibility`, `watchlist_visibility`, `stats_visibility`, `reviews_visibility`, `rankings_visibility` (enum `PRIVATE` default / `FRIENDS` / `PUBLIC`), `profile_searchable` (default `False`), `aggregate_contribution` (default `False`), `updated_at`. Creato lazy con default tutti privati; non registrato in Django Admin.
- **`Friendship` (`friendships`)** — coppia canonica `user_low < user_high` (CHECK + UQ coppia), `requested_by`, `status` (`PENDING`/`ACCEPTED`), `created_at`, `updated_at`, `accepted_at`. `requested_by` deve appartenere alla coppia (verificato in service con lock); vietate auto-amicizie, duplicati e richieste pendenti in direzioni opposte.
- **`UserBlock` (`user_blocks`)** — `blocker`/`blocked` (UQ coppia, CHECK no self-block), `created_at`. Il blocco elimina nella stessa transazione amicizia/richiesta pendente e revoca immediatamente la visibilità in entrambe le direzioni. Dati personali/relazionali non registrati in Admin.

### Regola di visibilità (`graph.can_view`)

- Titolare: sempre visibile a se stesso (se attivo).
- Utenti non autenticati/non attivi, profili non attivi, o qualsiasi blocco tra i due → mai.
- `PRIVATE`: solo titolare.
- `FRIENDS`: solo amicizia `ACCEPTED` (una richiesta `PENDING` non conferisce accesso).
- `PUBLIC`: qualsiasi utente autenticato attivo della piattaforma (non indicizzazione web).
- Un blocco prevale sempre; la rimozione/blocco revoca l'accesso alla richiesta successiva, senza cache condivise.

## API

| Metodo e percorso | Descrizione |
| --- | --- |
| `GET /api/v1/me/privacy` | Impostazioni proprie (default privati). |
| `PATCH /api/v1/me/privacy` | Aggiornamento parziale con enum `PRIVATE`/`FRIENDS`/`PUBLIC` e booleani; `null`, valori ignoti o campi extra → 400/422; nessuna modifica senza CSRF. |
| `GET /api/v1/users/search?q=&limit=` | Profili attivi con `profileSearchable=True`, esclusi self e utenti bloccati in qualsiasi direzione (query minima 2 caratteri); restituisce solo `{username, displayName, avatarUrl}`. |
| `GET /api/v1/users/{username}` | Profilo condiviso filtrato dalla privacy (dettagli sotto). Utente inesistente, non attivo, bloccato o profilo non visibile → **404 `NOT_FOUND` neutro**. |
| `GET /api/v1/friends` | Amicizie accettate `{friendshipId, user:{...}, since}`. |
| `GET /api/v1/friends/requests` | `{incoming: [...], outgoing: [...]}` con `{id, user, createdAt}`. |
| `POST /api/v1/friends/requests` | `{username}` → 201 richiesta `PENDING` (case-insensitive); target assente/bloccato/inattivo → 404 neutro `Utente non trovato.`; auto-richiesta, già amici o richiesta pendente (anche opposta) → 400 `VALIDATION_ERROR`. Audit `FRIEND_REQUEST_SENT`. |
| `POST /api/v1/friends/requests/{id}/accept` | Solo destinatario di una richiesta `PENDING` non bloccata → 200 con liste richieste aggiornate; altri/richiedente/terzi → 404. Audit `FRIEND_REQUEST_ACCEPTED`. |
| `POST /api/v1/friends/requests/{id}/reject` | Solo destinatario → 204 eliminando la richiesta; audit `FRIEND_REQUEST_REJECTED`. |
| `DELETE /api/v1/friends/{friendshipId}` | Partecipante: annulla richiesta pendente o rimuove amicizia accettata → 204; terzi → 404. Audit `FRIEND_REQUEST_CANCELLED`/`FRIEND_REMOVED`. |
| `GET /api/v1/blocks` | Elenco utenti bloccati `{user, createdAt}`. |
| `POST /api/v1/blocks` | `{username}` → 201 blocco (idempotente) + revoca amicizia/richiesta; self → 400; assente → 404; audit `USER_BLOCKED` una sola volta. |
| `DELETE /api/v1/blocks/{username}` | Sblocca → 204; blocco assente → 404; l'amicizia revocata non torna; audit `USER_UNBLOCKED`. |

Tutte le mutazioni richiedono sessione, CSRF e passano dal throttle DB-backed; il servizio usa transazioni con lock sulle righe utente/amicizia/blocco e gestisce l'`IntegrityError` della coppia canonica.

### Profilo condiviso (`GET /api/v1/users/{username}`)

Campi base: `username`, `displayName`, `avatarUrl`, `isSelf`, `relation` (`SELF`/`FRIENDS`/`OUTGOING_REQUEST`/`INCOMING_REQUEST`/`NONE`), `friendshipId` (se relazione pendente/accettata). Per ogni sezione: se non autorizzata il campo è `null` (nessun dato inviato), altrimenti:

- `ratings` (visibilità `ratingsVisibility`): `{animeId, title, titleOriginal, score}` ordinati per voto decrescente — nessuna nota/stato;
- `lists` (`listsVisibility`): record non `PLANNING` con `{animeId,title,status,progress,episodeCount,startedOn,completedOn}` — nessun voto/nota;
- `watchlist` (`watchlistVisibility`): record `PLANNING` con `{animeId,title,priority,updatedAt}`;
- `stats` (`statsVisibility`): aggregati (conteggi, episodi, tempo stimato, distribuzione voti, generi con ≥3 valutati, genere più visto, confronto community sintetico, tempo medio completamento) **senza timezone**;
- `reviews` (`reviewsVisibility` **e** visibilità della singola recensione: una recensione più restrittiva del profilo resta nascosta): `{animeId,title,body,spoiler,updatedAt}`; il flag spoiler è esposto e la UI nasconde il testo dietro `<details>`;
- `collections` (`rankingsVisibility` **e** visibilità della singola collezione): `{id,name,description,kind,scope,items:[{rank,animeId,title,personalScore,externalScore,difference,externalProvider}],updatedAt}`; manuali con ordine, dinamiche con primi 20 risultati calcolati dal backend sui dati del proprietario.

Mai esposti: email, note private, tag personali, recensioni private/non autorizzate, collezioni private, preferiti come flag separato, password/token/sessioni. Nessun dato di altri utenti entra in statistiche o ranking.

## UI

- **Community (`/community`):** ricerca profili, richieste ricevute/inviate (Accetta/Rifiuta/Annulla), lista amici (Rimuovi/Blocca), utenti bloccati (Sblocca), inviti per chi ha `canInvite` (creazione con email binding e scadenza, token mostrato una sola volta in campo readonly selezionabile con link `/register?invite=…`, elenco stati, Revoca). Nuova voce di navigazione «Community».
- **Profilo (`/users/[username]`):** card profilo con avatar/nome/relazione, pulsante «Chiedi amicizia» se `NONE`, link «Gestisci privacy» se self, sezioni solo se autorizzate (stato neutro «Nessuna sezione condivisa con te» se tutte `null`), recensioni con spoiler chiusi in `<details>`, statistiche aggregate, collezioni con elementi; 404 neutro «Profilo non disponibile».
- **Registrazione (`/register`):** form invito (token precompilato da `?invite=`), username, nome visualizzato, email, password, messaggio di successo e link al login; gestione errori neutri/limite richieste.
- **Impostazioni:** nuova card «Privacy e condivisione» con 7 select di visibilità, checkbox «Rendimi ricercabile» e consenso separato «Contribuisci alla media community» (default spento), salvataggio PATCH con CSRF e messaggi di stato/errore; descrizione aggiornata che tutto è privato per default.

## Test

- `backend/tests/test_social.py`: default e aggiornamento parziale privacy con validazione/isolamento/CSRF; ricerca profili solo opt-in, esclusione self/blocchi; ciclo completo richieste (invio, duplicati/direzioni opposte, liste, accettazione solo destinatario, rifiuto, annullamento, rimozione, audit, isolamento); blocchi (revoca amicizia/richieste, idempotenza, richieste impedite, unblock senza ripristino amicizia, audit); matrice profilo (PRIVATE/FRIENDS/PUBLIC, richiesta pendente senza accesso, amico vs estraneo, sezioni null vs popolate, recensione privata nascosta, collezione privata nascosta, assenza note/email/timezone anche nel payload grezzo, blocco immediato, utente sospeso 404).
- E2E Playwright (`social-flow.spec.ts`): creazione invito UI, registrazione nuovo utente con token monouso (riuso rifiutato), login nuovo utente senza sezione Inviti, ricerca profilo, richiesta amicizia (profilo ancora non disponibile da pendente), accettazione owner, accesso amico a Statistiche condivise ma non Watchlist privata, blocco owner con revoca immediata e scomparsa dalla ricerca; `accessibility.spec.ts` include Community con axe e smoke mobile 360 px include Community senza overflow.
