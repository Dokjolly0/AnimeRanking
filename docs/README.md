# Documentazione AnimeRank

Questa cartella raccoglie la documentazione operativa e le decisioni architetturali del progetto. La specifica funzionale di riferimento resta [`plan.md`](../plan.md) (v1.2).

## Struttura

- [`adr/`](adr/README.md) — Architecture Decision Records: decisioni accettate, proposte e sostituzioni.
- `development/` — guide di sviluppo, test e convenzioni: backend, frontend, auth, ruoli, catalogo, provider, library, ranking, export, dashboard/stats, rate limiting, contratto OpenAPI, E2E Playwright (`e2e.md`), integrazione continua e PostgreSQL reale (`ci.md`), deployment; funzionalità v0.2+ (`secondary-ratings.md`, `personal-tags.md`, `reviews.md`, `collections.md`, `advanced-stats.md`, `import-export.md`, `watch-cycles.md`, `rankings-community-sources.md`, `ops-configuration.md`, `invites.md`, `community-privacy.md`, `community-v05.md`, `admin-dashboard.md`, `deployment-vps.md`).
- `operations/` — procedure operative: [`backup.md`](operations/backup.md) (backup cifrato, chiave separata, restore-check su DB isolato), [`troubleshooting.md`](operations/troubleshooting.md) (manutenzione, troubleshooting e recovery).

## Processo ADR

1. Ogni decisione architetturale rilevante nasce da un file `docs/adr/NNNN-titolo.md` copiato da [`adr/0000-template.md`](adr/0000-template.md).
2. Lo stato iniziale è `Proposta`; diventa `Accettata` quando la decisione è confermata, oppure `Sostituita da ADR-XXXX`.
3. Una decisione accettata non si modifica nei fatti: si crea un nuovo ADR che la sostituisce e si aggiorna lo stato del precedente.
4. L'indice in [`adr/README.md`](adr/README.md) va tenuto allineato; il test `tests/test_docs.py` verifica coerenza tra indice, file e metadati minimi.

## Test della documentazione

Dalla radice del repository:

```powershell
python -m unittest discover -s tests -p "test_*.py"
```
