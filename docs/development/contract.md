# Contratto OpenAPI e client TypeScript

Il contratto delle API di dominio Django Ninja è versionato e committato in `backend/openapi.json`; il client TypeScript del frontend è generato da quello schema con `openapi-typescript` e usato tramite `openapi-fetch`.

## Generazione

```powershell
# 1. Backend: esporta lo schema deterministico (JSON ordinato, newline LF)
cd backend
.\.venv\Scripts\python.exe manage.py export_openapi
# output: backend/openapi.json

# 2. Frontend: rigenera i tipi
cd ..\frontend
pnpm generate:api
# output: frontend/src/lib/api/schema.d.ts
```

Verifica di allineamento (CI / pre-commit):

```powershell
cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_openapi.py -q
cd ..\frontend; pnpm check:api
```

- `manage.py export_openapi` accetta `--output <path>`; lo schema è serializzato con `json.dumps(..., indent=2, sort_keys=True, ensure_ascii=False)` per essere stabile tra esecuzioni.
- `backend/tests/test_openapi.py` rigenera lo schema in una cartella temporanea e fallisce se `backend/openapi.json` è disallineato, se mancano endpoint v0.1 attesi, se le `operationId` non sono uniche o se compaiono segreti.
- `pnpm check:api` (`openapi-typescript ... --check`) fallisce se `schema.d.ts` non corrisponde a `openapi.json`.

## Cosa contiene lo schema

- Tutti gli endpoint Django Ninja sotto `/api/v1/...`: health, auth (`/api/v1/auth/csrf`, `/logout`, `/logout-all`), `me` ed `export`, catalogo (`/anime`, `/anime/search`, `/anime/{anime_id}`), libreria (`/library`, `/library/{anime_id}`, `/library/{anime_id}/progress`), ranking, dashboard, stats.
- Schemi Pydantic con alias camelCase (proprietà OpenAPI in camelCase, validazione `additionalProperties: false` dove previsto), parametri query (inclusi alias come `genreMode`, `yearFrom`, `yearTo`), risposte tipizzate, sicurezza cookie `sessionAuth`.
- **Non** include gli endpoint JSON di `django-allauth` headless (`/api/v1/auth/browser/v1/...`, documentati in [`auth.md`](auth.md)): login, verifica 2FA, iscrizione TOTP, reset password sono chiamati dal frontend tramite un piccolo helper auth manuale (stesso dominio, cookie/CSRF), non tramite il client generato.

## Client frontend

`frontend/src/lib/api/client.ts`:

```ts
import createClient from "openapi-fetch";
import type { paths } from "./schema";

export const api = createClient<paths>({ credentials: "include" });
```

- Le chiamate usano path completi `/api/v1/...` (same-origin), quindi in produzione Caddy inoltra a Django e in sviluppo `next.config.ts` fa rewrite `/api/:path*` → `INTERNAL_API_URL` (default `http://localhost:8000`).
- Per le mutazioni il chiamante aggiunge `X-CSRFToken` (ottenuto da `GET /api/v1/auth/csrf`); il client non contiene logica di dominio né autorizzazione.
- Tipi utili: `components["schemas"]["..."]`, `operations[...]`, `ApiPaths` esportati da `client.ts`; non scrivere tipi di risposta a mano.

## Convenzioni di modifica

- Modifica prima lo schema/endpoint Django, poi esegui `export_openapi` e `pnpm generate:api`, committando insieme codice, `backend/openapi.json` e `schema.d.ts`.
- Modifiche breaking solo con nuova versione (`/api/v2`) o strategia additiva documentata (plan.md §13.5).
- Non modificare `schema.d.ts` a mano: è generato.
