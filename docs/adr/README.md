# Architecture Decision Records

| ID | Titolo | Stato | Data |
|---|---|---|---|
| [0001](0001-architecture-and-stack.md) | Architettura e stack definitivo | Accettata | 2026-12-19 |
| [0002](0002-auth-sessions-mfa.md) | Autenticazione, sessioni, MFA e logout | Accettata (dettagli M0 da verificare) | 2026-12-19 |
| [0003](0003-native-django-roles.md) | Ruoli e permessi con auth nativa Django | Accettata | 2026-12-19 |
| [0004](0004-signed-pagination-cursor.md) | Cursore di paginazione keyset firmato | Accettata | 2026-12-19 |
| [0005](0005-rate-limiting.md) | Rate limiting con contatori su PostgreSQL | Proposta | 2026-12-19 |
| [0006](0006-provider-gate.md) | Gate provider dati esterni | Proposta (gate aperto) | 2026-12-19 |

## Creare un nuovo ADR

1. Copiare [`0000-template.md`](0000-template.md) in `NNNN-titolo-breve.md` con il prossimo numero progressivo a quattro cifre.
2. Compilare tutte le sezioni e impostare `- Stato:` a `Proposta`.
3. Aggiungere la riga nell'indice qui sopra.
4. Eseguire `python -m unittest discover -s tests -p "test_*.py"` dalla radice.

## Stati ammessi

- `Proposta` — in discussione, non ancora vincolante.
- `Accettata` — vincolante; eventuali modifiche richiedono un nuovo ADR che la sostituisca.
- `Sostituita da ADR-NNNN` — superata da un'altra decisione.
