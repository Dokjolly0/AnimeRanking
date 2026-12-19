# Community v0.5: amici, confronto e moderazione

Implementazione di `plan.md` §4.2, §9.1 (sorgenti amici/community), §11.2–11.3 e §12.1 (moderazione).

## Gate community interna (`AppSetting.feature_flags`)

L'aggregato community è **disattivato di default**: `feature_flags["community_enabled"]` deve essere `true` (impostabile solo da Super Admin tramite `update_app_settings` / Django Admin, con audit). Senza flag:

- `GET /api/v1/anime/{id}/community-rating` → 200 `{enabled: false, sufficient: false, eligibleCount: null, averageScore: null, threshold: 5}`;
- `GET /api/v1/rankings?source=community` e le collezioni dinamiche con sorgente `community` → 400 `VALIDATION_ERROR` ("Community interna non attiva.").

## Voti visibili degli amici e ranking `source=friends`

- **Amici visibili:** amicizia `ACCEPTED`, entrambi gli account attivi, nessun blocco tra i due (in nessuna direzione), e `PrivacySetting.ratings_visibility` dell'amico in `FRIENDS` o `PUBLIC`. Richieste `PENDING`, voti `PRIVATE`, utenti senza riga privacy (default privato) e utenti bloccati sono esclusi. I voti dell'utente richiedente non entrano nella media degli amici.
- **`GET /api/v1/anime/{animeId}/friends-ratings`** (login): per l'anime esistente restituisce `{animeId, items:[{username, displayName, avatarUrl, score}]}` dei soli amici visibili che hanno un voto; nessuna email/nota/stato; 404 se l'anime non esiste.
- **Ranking `friends`:** universo = anime con almeno un voto di amico visibile; **media semplice** sui voti visibili (es. 8,0 e 9,0 → 8,5), conteggio `friendsVoteCount`; ordinamento per media decrescente (confronto razionale esatto `sum_tenths/count`, nessun arrotondamento prima del confronto), poi conteggio decrescente, titolo normalizzato, ID. `scope = "friends-ratings:visible-friends"`; scala 1–10.
- **Filtri comuni:** generi AND/OR, anno, formato sul catalogo; `status`, `favorite`, `tags`, `spoilerTags` applicati ai record del richiedente (se attivi, restringono agli anime presenti nella sua libreria con quei criteri). `provider` e `criterion` non si applicano.
- **Cursore firmato:** payload `{sum_tenths, friends_count, title_key, anime_id, offset}` legato a sorgente e filtri; manomissione/cambio filtri → 400 `INVALID_CURSOR`.
- **Collezioni dinamiche:** `filterConfig` accetta `source: "friends"`; risultati con gli stessi item/cursore e `scope`.

## Confronto voti e affinità — `GET /api/v1/users/{username}/compare`

- Richiede login; utenti attivi; non self (400); blocco, profilo non visibile o `ratingsVisibility` non autorizzata per il richiedente → **404 neutro** ("Confronto non disponibile."). Richieste pendenti non concedono accesso.
- Calcola i titoli valutati da entrambi (voti non nulli): `commonCount`, `items` ordinati per titolo con `{animeId, title, titleOriginal, myScore, theirScore, difference}` (differenza = mio − loro, half-up 2 decimali), `averageDifference`.
- **Affinità illustrativa (P3, `plan.md` §11.3):** `100 × (1 − MAE / 9)` con MAE media delle differenze assolute in valore assoluto sulla scala 1–10, limitata a 0–100 e arrotondata a 1 decimale; restituita solo con **almeno 5 titoli in comune** (`affinityMinCommon: 5`), altrimenti `null`. Non è una previsione psicologica né una garanzia di gusti simili; non usa dati non autorizzati.

## Aggregato community interna (media semplice con consenso e soglia)

- **Contribuenti eleggibili:** record `user_anime` con voto non nullo di utenti attivi (`is_active=True`, `status=ACTIVE`) che hanno `PrivacySetting.aggregate_contribution=True` (consenso separato, default `False`). La revoca del consenso, la sospensione o la modifica del voto aggiornano l'aggregato alla richiesta successiva (nessuna cache/materializzazione). Nessun voto bayesiano in v0.5.
- **Soglia:** `COMMUNITY_MIN_CONTRIBUTORS = 5` contribuenti distinti per anime. Sotto soglia **non** vengono esposti né media né conteggio (anti-identificazione): `sufficient: false, eligibleCount: null, averageScore: null`. A soglia raggiunta: media semplice half-up 2 decimali, `eligibleCount`, `sufficient: true`; mai nomi o voti individuali.
- **`GET /api/v1/anime/{animeId}/community-rating`** (login): `{animeId, enabled, threshold, sufficient, eligibleCount, averageScore}`; 404 se l'anime non esiste. `eligible_count`/`average_score` sono `null` se disattivata o sotto soglia.
- **Ranking `community`:** universo = anime con ≥5 contribuenti eleggibili; media semplice (confronto razionale esatto), tie-break contribuenti decrescenti, titolo, ID; `scope = "community-internal:consented-votes:minContributors=5"`; item con `communityScore` e `communityVoteCount`. Filtri comuni come per `friends` (stato/preferiti/tag sul richiedente); `provider`/`criterion` ignorati. Cursore firmato `{sum_tenths, contributor_count, title_key, anime_id, offset}`. Collezioni dinamiche supportano `source: "community"` (disattivato → 400).

## Segnalazioni e moderazione

- **Modello `ContentReport` (`content_reports`):** `reporter`, `target_type` (`REVIEW`), `target_id`, `reason` (testo max 1000, trim), `status` (`OPEN` default / `DISMISSED` / `ACTION_TAKEN`), `moderator`, `created_at`, `updated_at`, `resolved_at`; UQ parziale su `(reporter, target_type, target_id)` per `status=OPEN` (nessuna doppia segnalazione aperta).
- **`POST /api/v1/reports`** (login + CSRF): `{targetType: "REVIEW", targetId, reason}` → 201 `ReportOut`. La recensione deve essere esistente, non nascosta dalla moderazione e visibile al segnalante secondo privacy del profilo (`reviewsVisibility`) e visibilità della singola recensione; altrimenti 404 neutro "Contenuto non trovato."; tipo/ID/motivo non validi o duplicato aperto → 400/422; audit `REPORT_CREATED` (senza motivo). Limite/rate limit ordinari.
- **Moderazione (Django Admin + service):** `moderate_report(actor, report_id, action="dismiss"|"action_taken")` richiede utente attivo staff con permesso nativo `social.change_contentreport` (Super Admin o gruppo `Admin`, a cui il post_migrate assegna `view_contentreport`/`change_contentreport`). `dismiss` → `DISMISSED`; `action_taken` → `ACTION_TAKEN` e imposta `Review.hidden_by_moderation=True` (la recensione sparisce dalle viste condivise senza essere distrutta; il proprietario la conserva nei propri dati/export). Una segnalazione già risolta → errore; audit `REPORT_DISMISSED`/`REPORT_ACTION_TAKEN`; `resolved_at` e `moderator` valorizzati. In Django Admin (`/admin/`): elenco filtrabile, campi in sola lettura, azioni «Respingi» e «Nascondi contenuti e registra azione», nessuna aggiunta/modifica/eliminazione diretta; visibile a staff con permesso di vista. I dati di segnalazione non sono esposti da endpoint pubblici.

## UI

- **Ranking (`/rankings`):** sorgenti «Amici (media dei voti visibili)» e «Community interna (voti con consenso)» con titoli, scope, descrizioni, punteggi `friendsScore`/`communityScore`, conteggi «N amici»/«N contribuenti» e stati vuoti dedicati; anche nel builder e nel dettaglio delle collezioni dinamiche.
- **Scheda anime:** nella colonna valutazioni compaiono «Voti degli amici» (nomi e voti visibili, oppure messaggio nessun voto) e «Community interna» (media + contribuenti, «Dati insufficienti: servono almeno 5 contribuenti…» oppure «Community interna non attiva.»).
- **Profilo condiviso:** pulsante «Confronta i vostri voti» con riepilogo (titoli in comune, differenza media, affinità indicativa con soglia 5), lista dei titoli con i due voti e differenza, nota illustrativa, messaggio neutro se il confronto non è autorizzato; per ogni recensione visibile altrui un blocco `<details>` «Segnala recensione» con motivo e invio (CSRF), esito/errore accessibile. Le recensioni nascoste dalla moderazione non compaiono nel profilo.

## Test

- `backend/tests/test_community_v05.py`: ranking amici con visibilità FRIENDS/PUBLIC/PRIVATE, amicizie pending, blocchi, consenso revocato, media esatta, tie-break, filtri, paginazione/cursore; confronto con 5 titoli (differenze, media, affinità 93.3) e meno di 5 (`affinity: null`), privacy/b locchi/self/pending; endpoint `friends-ratings` (solo amici visibili, 404, 401) e `community-rating` (gate flag, 4→5→6 contribuenti, sospensione e revoca consenso, nessun conteggio sotto soglia, nessun dato individuale); ranking community con ordinamento/tie-break/filtri/cursore e collezione dinamica, disattivazione flag; segnalazioni (visibilità, duplicati, validazioni, 404 neutrali), moderazione con permessi Admin nativi, dismiss/action_taken, review nascosta dal profilo e non più segnalabile, audit, CSRF.
- `backend/tests/test_concurrency.py` (PostgreSQL reale): due richieste di amicizia opposte concorrenti → una sola riga `PENDING` e un `GraphValidationError`; riscatto concorrente dello stesso invito → un solo utente creato e un `InviteInvalidError`.
- E2E Playwright (`social-flow.spec.ts`): il nuovo utente condivide voti/recensione FRIENDS, l'owner vede il ranking amici (scope, 1 amico, 8,0), i voti degli amici e «Community interna non attiva.» nella scheda anime, la recensione sul profilo, invia una segnalazione e usa il confronto voti (0 titoli comuni), poi blocca l'amico con revoca immediata; `tracker-flow` continua a passare. Configurazione E2E SQLite con WAL + busy_timeout per evitare lock intermittenti fra richieste concorrenti del dev server.
