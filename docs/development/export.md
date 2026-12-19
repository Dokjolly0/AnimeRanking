# Export JSON dei dati personali (v0.1)

Endpoint `GET /api/v1/me/export` (autenticazione `SessionAuth`, `401` senza sessione). Genera uno snapshot JSON versionato dei soli dati dell'utente derivato dalla sessione e lo restituisce come download:

- `Content-Type: application/json; charset=utf-8`
- `Content-Disposition: attachment; filename="animerank-export.json"`
- `Cache-Control: private, no-store`

Implementazione: `apps/library/export.py::build_user_export(user)` + router `api/me.py`.

## Schema (`schemaVersion: 1`)

```json
{
  "schemaVersion": 1,
  "exportedAt": "2026-12-19T12:00:00+00:00",
  "user": {
    "id": 2,
    "username": "alice",
    "email": "alice@example.com",
    "displayName": "alice",
    "locale": "it",
    "timezone": "UTC"
  },
  "entries": [
    {
      "animeRef": {
        "internalId": 1,
        "externalRefs": [
          {
            "provider": "fake",
            "externalId": "fake-export-1",
            "sourceUrl": "https://example.invalid/export"
          }
        ]
      },
      "title": "Anime Completato",
      "titleOriginal": "Kanjō Anime",
      "status": "COMPLETED",
      "progress": 12,
      "score": 9.5,
      "startedOn": "2026-10-01",
      "completedOn": "2026-10-12",
      "favorite": true,
      "priority": "HIGH",
      "privateNote": "Nota privata di Alice",
      "createdAt": "2026-12-19T12:00:00+00:00",
      "updatedAt": "2026-12-19T12:05:00+00:00"
    }
  ]
}
```

- `entries` contiene tutti i record `UserAnime` dell'utente, ordinati per `created_at, id`; i campi personali sono sempre presenti (valori mancanti = `null`, non 0). `score` è il voto personale in decimi espresso come decimale 1–10 (o `null`); il valore interno `score_tenths` non viene esposto.
- `animeRef.internalId` è l'ID interno del catalogo; `externalRefs` elenca i mapping provider consentiti (`provider`, `externalId`, `sourceUrl` o `null`).
- `user` contiene solo i dati del titolare (id, username, email, displayName, locale, timezone).
- **Non** vengono inclusi: credenziali, hash password, token, sessioni, chiavi TOTP/codici di recupero, dati di altri utenti, note o record altrui, segreti, contenuti di catalogo di provider non esportabili. Le note private sono incluse perché sono dati propri dell'utente.
- `exportedAt` è generato al momento della richiesta; l'export è un'istantanea e non sostituisce il backup del server.
- Lo schema è versionato (`schemaVersion`, attualmente `1`); modifiche incompatibili richiederanno una nuova versione. L'export CSV e l'import sono previsti rispettivamente in v0.3/P1.

## Test (`backend/tests/test_export.py`)

- `401` senza sessione.
- Header di download/cache; JSON valido; `schemaVersion == 1`; `exportedAt` ISO; utente corrente.
- Record dell'utente con tutti i campi (voto 9.5, date, preferito, priorità, nota, mapping esterno) e record senza voto/date (`null`/liste vuote).
- Isolamento: nessun dato/nota/titolo di altri utenti nel file; l'export di un altro utente contiene solo i propri record; utente senza dati → `entries: []`.
- Assenza di stringhe sensibili (`password`, `session`) e dei dati altrui nel corpo.
