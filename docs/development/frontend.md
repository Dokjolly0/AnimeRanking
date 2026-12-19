# Frontend — sviluppo e test

Il frontend AnimeRank è un'app **Next.js 16** (App Router) in TypeScript, con Tailwind CSS 4 e componenti in stile shadcn/ui sotto `src/components/ui/`. È responsabile solo della presentazione: non accede al database, non contiene logica di dominio né autorizzazione e chiama solo l'API Django.

## Requisiti e comandi

- Node.js 24 (LTS compatibile con Next.js 16)
- pnpm 10
- Backend Django avviato su `http://localhost:8000` per lo sviluppo locale

```powershell
cd frontend
pnpm install --frozen-lockfile
pnpm dev        # http://localhost:3000
pnpm lint       # ESLint
pnpm typecheck  # TypeScript strict, nessun emit
pnpm build      # build produzione (standalone)
pnpm check:api  # verifica che schema.d.ts sia allineato a backend/openapi.json
```

Generazione tipi API: `pnpm generate:api` (vedi [`contract.md`](contract.md)).

## Avvio locale con backend

```powershell
# Terminale 1 — backend
cd backend
.\.venv\Scripts\Activate.ps1
python manage.py migrate
python manage.py bootstrap_admin --username owner --email owner@example.com
python manage.py runserver 8000

# Terminale 2 — frontend
cd frontend
pnpm dev
```

Aprire `http://localhost:3000`: le pagine applicative reindirizzano a `/login` senza sessione. In sviluppo il browser chiama `/api/*` su Next (`:3000`) e `next.config.ts` inoltra la richiesta a Django (`INTERNAL_API_URL`, default `http://localhost:8000`). `config/settings/local.py` include `http://localhost:3000` e `http://127.0.0.1:3000` in `CSRF_TRUSTED_ORIGINS` così cookie e CSRF restano same-origin pur con il rewrite. In produzione Caddy instrada `/api/*`, `/admin/*`, `/static/*` direttamente a Django e tutto il resto a Next.

## Struttura attuale

```text
frontend/src/
  app/
    layout.tsx              # lang="it", metadata, viewport, tema
    globals.css             # token tema scuro, focus, reduced motion
    login/page.tsx          # login + verifica MFA (credenziali → codice TOTP/recupero)
    (app)/
      layout.tsx            # AppShell: guardia sessione, navigazione, logout
      page.tsx              # Dashboard collegata a GET /api/v1/dashboard (+1 episodio)
      explore/page.tsx      # Esplora: ricerca paginata + aggiunta rapida anime mancante (proprietario)
      anime/[id]/page.tsx   # scheda anime: dettagli, voto esterno, gestione libreria completa
      library/page.tsx      # Le mie liste: filtri stato/preferiti, paginazione, riepilogo record
      rankings/page.tsx     # Ranking: sorgente, filtri combinabili, scope, paginazione
      settings/page.tsx     # Impostazioni: profilo, MFA TOTP, export JSON, logout-all
    healthz/route.ts        # health check minimale per Compose
  components/
    app-shell.tsx           # layout applicativo, nav, utente, "Esci"
    coming-soon.tsx         # segnaposto sezioni
    ui/button.tsx           # componente base + buttonVariants (cva)
  lib/
    api/client.ts           # client openapi-fetch tipizzato (schema generato)
    api/auth.ts             # helper CSRF, login, 2FA, logout, logout-all (allauth headless)
    api/schema.d.ts         # generato da backend/openapi.json — non modificare a mano
    utils.ts                # cn(): clsx + tailwind-merge
```

## Autenticazione lato frontend

- `src/lib/api/auth.ts` incapsula gli endpoint `django-allauth` headless (`/api/v1/auth/browser/v1/...`) e CSRF/logout mappando le risposte in esiti tipizzati (`ok`, `mfa_required`, `error` con messaggio italiano; gestione `429` e `Retry-After`).
- Flusso login: `loginWithPassword` → se `200` con `meta.is_authenticated` accesso riuscito; se `401` con flow pendente `mfa_authenticate` la pagina mostra il campo codice e chiama `verifyMfaCode`; errori mostrati in `role="alert"`. Dopo il login si torna a `/` o al `next` interno validato (niente open redirect).
- `AppShell` verifica `GET /api/v1/me` a ogni cambio rotta: `401` → redirect a `/login?next=...`; `200` → mostra navigazione, nome/ruolo derivato e pulsante "Esci" (`logoutClose current`, poi `/login`). Un errore di rete mostra stato con "Riprova".
- Le mutazioni del client usano `getCsrfToken()` (`GET /api/v1/auth/csrf`) e header `X-CSRFToken`; i cookie di sessione sono HttpOnly e gestiti dal browser (same-origin). La dashboard invia `POST /api/v1/library/{id}/progress` con `Idempotency-Key: crypto.randomUUID()`.
- La pagina `/login` reindirizza subito a `/` se esiste già una sessione valida; la registrazione pubblica non è presente (chiusa lato backend).

## Dashboard (`(app)/page.tsx`)

Collegata a `GET /api/v1/dashboard` (tipi generati): stato di caricamento con skeleton e `role="status"`, errore con pulsante "Riprova", riepilogo conteggi (in visione, completati, da guardare, voto medio), lista "In visione" con pulsante `+1 episodio` per riga, "Prossimi dalla watchlist" per priorità, card "Il tuo genere preferito" con top 5 (o messaggio se meno di 3 titoli valutati), collegamenti a Esplora/Impostazioni. Nessun dato è calcolato lato frontend.

## Esplora (`(app)/explore/page.tsx`)

- **Ricerca:** form con input `type="search"` + pulsante "Cerca" (invio esplicito o Enter; nessuna richiesta per ogni tasto). Query < 2 caratteri → messaggio senza chiamata API; altrimenti `GET /api/v1/anime/search?q=&limit=20` tramite client generato. Risultati in griglia responsive con titolo, titolo originale, formato/anno/episodi, badge "Locale" per `origin=MANUAL`, chip generi, link alla scheda `/anime/{id}`. Stato vuoto con suggerimento; "Carica altri risultati" usa il `nextCursor` firmato; skeleton durante il caricamento; errori in `role="alert"`; `401` → `/login`.
- **Aggiunta rapida (solo proprietario):** al mount `GET /api/v1/me`; se `roleLabel === "Super Admin"` compare il pulsante "Aggiungi anime mancante" (anche nello stato vuoto, con titolo precompilato dalla query) e vengono caricati i generi da `GET /api/v1/anime/genres`. Il form ha: titolo visualizzato (obbligatorio), titolo originale, titoli alternativi (uno per riga), formato, stato pubblicazione, data inizio, episodi, durata, URL copertina http/https, sinossi, checkbox generi. Il submit invia `POST /api/v1/anime` con `X-CSRFToken`; `201` → navigazione a `/anime/{id}`; `403` ("Solo il proprietario…"), `429`, `400` (messaggio dall'envelope) e `422` gestiti in `role="alert"`. I non proprietari non vedono il form e il backend rifiuta comunque con 403.
- La verifica di questo task è `pnpm lint`, `pnpm typecheck`, `pnpm build` (tutte verdi; la route dinamica `/anime/[id]` è in Partial Prerender con `AppShell` avvolto in `<Suspense>` nel layout del gruppo `(app)`).

## Scheda anime (`(app)/anime/[id]/page.tsx`)

- Carica in parallelo `GET /api/v1/anime/{anime_id}` e `GET /api/v1/library/{anime_id}` (404 libreria = titolo non in lista personale; 404 anime o id non valido → stato "Anime non trovato"; 401 → `/login`; errore con "Riprova").
- **Dettagli:** titolo visualizzato/originale, badge origine (`MANUAL` = "Catalogo locale"), formato, stato pubblicazione, date, episodi, durata, chip generi, sinossi, elenco dei titoli registrati. Riquadro "Voto community esterna": se `externalRating` esiste mostra punteggio /10, fonte, numero voti, data aggiornamento e link alla fonte (se presente); altrimenti "Non disponibile dalla fonte." (mai 0 inventato).
- **Libreria:** se assente, pulsante "Aggiungi alla watchlist" → `PUT /api/v1/library/{anime_id}` con corpo completo (`PLANNING`, progresso 0, preferito false, priorità NORMAL, nota vuota) e CSRF. Se presente:
  - stato (`select` → `PATCH` con `version`), priorità watchlist (`select` → `PATCH`);
  - progresso con pulsante `+1 episodio` (`POST .../progress` + `Idempotency-Key` UUID; disabilitato al raggiungimento del totale noto), barra di progresso solo se il totale è noto, campo "Imposta progresso manualmente" con validazione lato client + `PATCH progress`;
  - voto personale: campo testuale decimale (virgola o punto, 1–10, max un decimale), "Salva voto" → `PATCH score`, "Rimuovi voto" → `PATCH score: null`; etichetta "Non valutato" se null;
  - "Aggiungi/Rimuovi dai preferiti" → `PATCH favorite`;
  - nota privata (`textarea` max 5000) → `PATCH privateNote`; date inizio/fine → `PATCH startedOn/completedOn`;
  - rimozione in due passaggi (avviso conseguenze + "Confermi: rimuovi" / "Annulla") → `DELETE`.
- Ogni risposta `200` riallinea lo stato locale (incluso `version`) e riporta un messaggio `role="status"`; `409` mostra il conflitto di versione ("aggiornato in un'altra scheda"), `429`, `400` (messaggio dall'envelope), `403/422` messaggi dedicati in `role="alert"`. Tutte le mutazioni sono disabilitate durante `saving` per evitare doppie richieste; il backend resta l'unica fonte di verità.
- Verifica del task: `pnpm lint`, `pnpm typecheck`, `pnpm build` verdi.

## Le mie liste (`(app)/library/page.tsx`)

- Carica `GET /api/v1/library?limit=20` con filtri `status` e `favorite` (select "Stato di visione" e "Preferiti"). Il cambio filtro azzera la lista, mostra lo skeleton e richiama l'API; il cursore firmato viene passato com'è e comunque vincolato ai filtri correnti lato backend.
- Ogni scheda mostra: titolo (link a `/anime/{id}`), badge stato con stile dedicato (non solo colore: testo esplicito), badge "★ Preferito", titolo originale, formato/anno/generi, anteprima nota privata (`line-clamp-2`), progresso `progress/totale ?? "?"`, voto personale o "Non valutato", priorità, date inizio → fine, pulsante "Apri scheda".
- Stati: caricamento (skeleton + `role="status"`), errore (`role="alert"` con "Riprova" che incrementa `reloadKey`), lista vuota senza filtri (invito a Esplora) e lista vuota con filtri ("Azzera filtri"). "Carica altri titoli" usa `nextCursor` e accoda i risultati; `401` → `/login`.
- Verifica del task: `pnpm lint`, `pnpm typecheck`, `pnpm build` verdi.

## Ranking (`(app)/rankings/page.tsx`)

- Form filtri: sorgente (`personal` / `external`), combinazione generi (`all` AND / `any` OR), stato personale, formato, `yearFrom`, `yearTo`, generi da checkbox (`GET /api/v1/anime/genres`) e `provider` (visibile solo per `external`). Validazione client su anni 1900–2100 e `yearFrom <= yearTo`; gli errori del backend (`400/422`, `429`) e di rete sono mostrati in `role="alert"` con "Riprova".
- "Mostra ranking" applica i filtri (nuovo oggetto `applied` → effetto di fetch) e `GET /api/v1/rankings` con `limit=20`; "Azzera filtri" ripristina i default. "Carica altri risultati" usa `nextCursor` firmato e accoda gli item mantenendo le posizioni `rank` restituite dal backend.
- Intestazione risultati: nome sorgente, totale, scala 1–10, **scope** dichiarato (`my-rated-anime` / `external-snapshots:...`) con spiegazione esplicita che il ranking esterno riguarda gli snapshot presenti nel catalogo locale e non l'intero catalogo del provider.
- Lista responsive (non solo tabella): badge posizione numerico, titolo linkato alla scheda, titolo originale, formato/anno, per l'esterno provider e numero voti (più il voto personale se presente), punteggio grande a destra etichettato "Voto personale" o "Voto esterno". Stato vuoto con messaggio specifico per sorgente e pulsanti "Azzera filtri"/"Vai a Esplora".
- Verifica del task: `pnpm lint`, `pnpm typecheck`, `pnpm build` verdi.

## Impostazioni (`(app)/settings/page.tsx`)

- **Profilo:** `GET /api/v1/me`; mostra username, nome visualizzato, email (solo propria), ruolo derivato (`roleLabel`), stato, lingua e timezone. Errore con "Riprova"; `401` → `/login`.
- **MFA TOTP:** chiave `fetchTotpSetup()` in `src/lib/api/auth.ts` — `GET /api/v1/auth/browser/v1/account/authenticators/totp`:
  - `200` con `data.type === "totp"` → riquadro "MFA attiva su questo account.";
  - `404` con `meta.secret`/`meta.totp_url` → passi guidati: link `otpauth://` per l'app, chiave segreta in `<code>`, avviso di non condividerla, campo codice e "Attiva MFA" (`POST .../account/authenticators/totp` con `X-CSRFToken`); `200` → stato aggiornato a MFA attiva e messaggio `role="status"`; codice non valido → `role="alert"`;
  - `401` → sessione scaduta; altri errori → messaggio con possibilità di ricaricare.
- **I tuoi dati:** "Scarica export JSON" chiama `GET /api/v1/me/export` con il client tipizzato e genera un download locale `animerank-export.json` (Blob); gestisce `429` ("limite di esportazioni per ora"), `401`, errore di rete; nota sul limite 10 export/ora e sul fatto che l'export non sostituisce il backup server.
- **Sessioni e dispositivi:** "Esci da tutti i dispositivi" in due passaggi (avviso: viene chiusa anche la sessione corrente + "Confermi: esci da tutti"/"Annulla") → `POST /api/v1/auth/logout-all` con CSRF → `/login`. Il logout singolo resta nella sidebar (`Esci`, solo sessione corrente).
- Verifica del task: `pnpm lint`, `pnpm typecheck`, `pnpm build` verdi.

## E2E Playwright (`frontend/e2e/`)

Configurazione in `frontend/playwright.config.ts` (Chromium, un worker, `webServer` backend + frontend, trace/screenshot su failure) e test `e2e/tracker-flow.spec.ts`: flusso completo proprietario con MFA/export/logout-all e smoke mobile 360×800 per utente ordinario. Comandi e dettagli in [`e2e.md`](e2e.md).

## Convenzioni UI

- Tema scuro di default (token `--background`, `--surface`, `--surface-strong`, `--border`, `--foreground`, `--muted`, `--accent`, `--accent-strong`, `--success` in `globals.css`); testi in italiano, `lang="it"`.
- Focus visibile (`:focus-visible`), `aria-current="page"` sulla voce attiva, `role="alert"`/`role="status"` per errori e caricamenti, label esplicite, target mobile ≥ 44 px, rispetto di `prefers-reduced-motion`.
- Layout responsive: sidebar su desktop (`lg:`), navigazione orizzontale scrollabile su mobile; contenuto in `<main id="contenuto">`.
- Nessuna telemetria o font di terze parti: stack di font di sistema.

## Test e verifiche

- **Statici:** `pnpm lint`, `pnpm typecheck`, `pnpm build`, `pnpm check:api` (tutti verdi).
- **E2E Playwright:** `pnpm test:e2e` avvia backend Django E2E (SQLite seed) e Next dev e verifica il flusso completo login/MFA/Esplora/scheda/libreria/dashboard/ranking/export/logout-all + smoke mobile 360 px senza overflow. Dettagli, setup e limiti in [`e2e.md`](e2e.md).

## Note

- `next.config.ts`: `output: "standalone"`, `cacheComponents: true`, rewrite `/api/:path*` → `INTERNAL_API_URL`. Le pagine attuali sono Client Components e non espongono dati privati in payload statici: l'accesso ai dati avviene solo dopo la verifica di sessione nell'AppShell.
- Evitare `window.location` per la navigazione interna (regola ESLint di Next); usare `useRouter`.
