# ADR-0005 — Rate limiting con contatori su PostgreSQL

- **Stato:** Proposta
- **Data:** 2026-12-19
- **Decisione collegata:** §3.5, §17.1 di [`plan.md`](../../plan.md)

## Contesto

Login, reset password, inviti e operazioni sensibili devono essere protetti da abusi e brute force. La v0.1 gira su Docker Compose con un numero ridotto di utenti e senza Redis o worker dedicati. Le soglie numeriche e la libreria precisa vanno confermate in M0.

## Opzioni considerate

- **Redis + middleware dedicato** — più performante su larga scala, ma aggiunge un servizio e complessità operativa non giustificata in v0.1.
- **Solo rate limit in memoria** — non condiviso tra processi/restart, inadatto.
- **`django-axes` + throttle Django Ninja con contatori in PostgreSQL** — scelta proposta.

## Decisione proposta

1. `django-axes` protegge login e tentativi falliti; il throttle Django Ninja copre reset, inviti e operazioni sensibili.
2. I contatori vivono in PostgreSQL e sono condivisi tra i processi API; niente Redis nella v0.1.
3. Le risposte di limite sono `429 RATE_LIMITED` con header `Retry-After`; i messaggi sono neutri per non favorire l'enumerazione degli account.
4. Le soglie sono configurabili per ambiente e documentate; valori iniziali proposti da confermare in M0, ad esempio login 5 tentativi falliti / 15 minuti per coppia username+IP, reset 3 richieste / ora per email+IP, endpoint mutanti 120 richieste / minuto per utente. I valori definitivi saranno fissati in questo ADR al passaggio ad Accettata.
5. Pulizia dei record di throttling/axes tramite management command/cron, senza worker dedicato.

## Conseguenze

- Nessun nuovo servizio da mantenere in v0.1; il costo è qualche query in più sulle richieste protette.
- Se in futuro il carico o il multi-istanza lo richiederanno, Redis sarà valutato con un nuovo ADR.

## Verifica

- Test di login ripetuto oltre soglia → 429 con `Retry-After`; reset con risposta neutra; test che un utente/endpoint non blocchi gli altri.
- Verifica in CI che i contatori sopravvivano a un nuovo client/processo API (storage condiviso).
