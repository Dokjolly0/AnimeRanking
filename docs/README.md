# Documentazione AnimeRank

Questa cartella raccoglie la documentazione operativa e le decisioni architetturali del progetto. La specifica funzionale di riferimento resta [`plan.md`](../plan.md) (v1.2).

## Struttura

- [`adr/`](adr/README.md) — Architecture Decision Records: decisioni accettate, proposte e sostituzioni.
- `development/` — guide di sviluppo, test e convenzioni (aggiunte progressivamente con i task).
- `operations/` — procedure operative: [`backup.md`](operations/backup.md) (backup cifrato, chiave separata, restore-check su DB isolato).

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
