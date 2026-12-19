# ADR-0004 — Cursore di paginazione keyset firmato

- **Stato:** Accettata
- **Data:** 2026-12-19
- **Decisione collegata:** §16.1, §16.3 di [`plan.md`](../../plan.md)
- **Esito implementazione:** utility `api/cursor.py` (`django.core.signing` + salt dedicato); usata da ricerca catalogo, lista libreria e ranking (personale/esterno) con envelope `INVALID_CURSOR`; test di manomissione e riuso con query/filtri diversi in `backend/tests/test_catalog.py`, `test_library.py`, `test_rankings.py`. Ogni superficie usa un salt dedicato e vincola il cursore ai filtri correnti; il payload è validato prima dell'uso nella query.

## Contesto

Il ranking e le liste usano paginazione keyset con cursore opaco. Un payload base64url non offre alcuna protezione: un client può decodificarlo, modificarlo e inviarlo al server. Il cursore deve essere stabile tra pagine, non rivelare logica interna e non diventare un vettore di injection o di accesso a dati non consentiti.

## Decisione

1. **Payload:** `{sort, key, id, filtersHash}` con tipi e valori validati; la chiave di ordinamento include il tie-break e l'ID per un ordine stabile. Il payload non sostituisce i filtri correnti, che il server applica sempre.
2. **Firma:** il payload viene serializzato con schema tipizzato, firmato lato server con HMAC tramite `django.core.signing` (salt dedicato, segreto server; nessuna chiave nel client) e codificato in base64url. Il base64url è solo trasporto, non sicurezza.
3. **Verifica:** a ogni richiesta il server controlla nell'ordine firma, formato/schema, coerenza con ordinamento e filtri correnti. Deve verificare la firma prima di decodificare/usare il payload.
4. **Errori:** firma non valida, payload malformato, cursore scaduto/non supportato o sort/filtri incoerenti producono `400 INVALID_CURSOR`; i valori decodificati sono usati solo come parametri tipizzati nella query, mai interpolati.
5. **Limiti:** default 20 elementi per pagina, massimo 50; niente offset profondi. Se in futuro serve un cursore con chiave dedicata ruotabile, la rotazione è un nuovo ADR.

## Conseguenze

- Un cursore manomesso viene rifiutato e non può alterare filtri o ordinamenti.
- Il segreto di firma è solo lato server, come gli altri segreti Django; eventuali test usano la configurazione di test, non segreti di produzione.

## Verifica

- Unit test di round-trip, firma alterata, payload alterato, sort/filtri incompatibili, scadenza.
- Test T32 e test di paginazione T12.
