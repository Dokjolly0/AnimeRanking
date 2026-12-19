# ADR-0001 — Architettura e stack definitivo

- **Stato:** Accettata
- **Data:** 2026-12-19
- **Decisione collegata:** §13 di [`plan.md`](../../plan.md)

## Contesto

AnimeRank è una web app self-hosted, inizialmente privata e predisposta per più utenti. Serve un backend solido per dominio, autorizzazioni, sessioni, amministrazione e API, e una UI moderna e accessibile. La direzione scelta dall'utente è Python/Django con UI Next.js, a costo di un'architettura a due runtime.

## Opzioni considerate

- **Next.js full-stack** — un solo linguaggio, ma auth/admin da costruire e minore aderenza alla preferenza Python.
- **Django + template/HTMX** — un solo runtime, ma UI più artigianale rispetto all'obiettivo.
- **Django + Next.js** — due runtime e un contratto API da mantenere; vantaggi: Django proprietario di auth, sessioni, admin e dominio, Next.js dedicato alla presentazione.

## Decisione

Si adotta lo stack definitivo:

| Componente | Tecnologia |
|---|---|
| Frontend | Next.js + TypeScript |
| UI | Tailwind CSS + shadcn/ui |
| Backend | Django |
| API REST | Django Ninja |
| Autenticazione | Django + `django-allauth` |
| Database | PostgreSQL |
| Reverse proxy | Caddy |
| Deployment | Docker Compose |
| Testing | pytest + Playwright |
| Repository | Monorepo Git (`backend/`, `frontend/`, `docs/`, `tests/`) |

Confini vincolanti: Django è l'unico proprietario di dominio, autenticazione, sessioni, admin e query; Next.js non accede al database, non chiama i provider esterni e non contiene logica di autorizzazione. Il browser usa lo stesso dominio servito da Caddy; le mutazioni passano dall'API Django sotto `/api/v1`, documentata con OpenAPI generato e client TypeScript generato. Per la v0.1 non si introducono microservizi né worker/queue dedicati.

## Conseguenze

- Due immagini applicative (`api`, `web`) più `caddy` e `db`, con un solo contratto API versionato e drift check in CI.
- Se in M0 il doppio runtime mostrasse attrito eccessivo, la revisione richiede un nuovo ADR; non sono ammesse eccezioni silenziose ai confini.

## Verifica

- Struttura del monorepo coerente con §13.3 di `plan.md`.
- Test E2E che attraversano UI Next.js e API Django con cookie di sessione e CSRF.
- CI che fallisce se OpenAPI o client generato non sono allineati.
