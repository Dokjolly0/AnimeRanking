# Frontend — sviluppo e test

Il frontend AnimeRank è un'app **Next.js 16** (App Router) in TypeScript, con Tailwind CSS 4 e componenti in stile shadcn/ui sotto `src/components/ui/`. È responsabile solo della presentazione: non accede al database, non contiene logica di dominio né autorizzazione e chiamerà l'API Django.

## Requisiti

- Node.js 24 (LTS compatibile con Next.js 16)
- pnpm 10

## Setup e comandi

```powershell
cd frontend
pnpm install --frozen-lockfile
pnpm dev        # sviluppo su http://localhost:3000
pnpm lint       # ESLint
pnpm typecheck  # TypeScript strict, nessun emit
pnpm build      # build produzione
```

## Struttura attuale

```text
frontend/
  src/
    app/
      layout.tsx     # lang="it", metadata, viewport
      page.tsx       # landing pubblica AnimeRank (v0.1 in costruzione)
      globals.css    # token tema scuro predefinito, focus, reduced motion
    components/ui/
      button.tsx     # primo componente base in stile shadcn/ui
    lib/
      utils.ts       # cn(): clsx + tailwind-merge
```

## Convenzioni UI

- Tema scuro di default: sfondo blu antracite, superfici grigio-blu, accento lavanda, verde per stato completato (token in `globals.css`).
- Testi in italiano; attributi `lang="it"` e label accessibili.
- Focus visibile con `:focus-visible`; rispetto di `prefers-reduced-motion`; nessuna informazione veicolata dal solo colore.
- La landing attuale è un segnaposto pubblico: le pagine applicative (login, dashboard, esplora, library, ranking, impostazioni) arriveranno con i rispettivi task e chiameranno solo l'API Django.
- Il client API sarà generato da OpenAPI; non scrivere tipi di risposta a mano quando il contratto sarà disponibile.

## Client API e contratto OpenAPI

I tipi sono generati da `backend/openapi.json` in `src/lib/api/schema.d.ts` e usati con `openapi-fetch` (`src/lib/api/client.ts`). Comandi: `pnpm generate:api`, `pnpm check:api` (drift check). Dettagli in [`contract.md`](contract.md). In sviluppo `next.config.ts` inoltra `/api/:path*` a Django (`INTERNAL_API_URL`, default `http://localhost:8000`); in produzione Caddy instrada `/api/*` direttamente a Django.

## Test eseguiti in questo task

Non essendoci ancora comportamento interattivo né collegamento all'API, la verifica del task è composta da:

```powershell
pnpm lint
pnpm typecheck
pnpm build
```

I test end-to-end Playwright verranno introdotti con il flusso di login (M1) e faranno parte di `frontend/e2e/`.

## Note

- `next.config.ts` mantiene la configurazione Tailwind/Turbopack generata da `create-next-app`. Le esigenze di rendering dinamico per dati privati saranno riviste quando arriveranno le pagine autenticate.
- Non sono presenti telemetria o font di terze parti: il layout usa uno stack di font di sistema.
