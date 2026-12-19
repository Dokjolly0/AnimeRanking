# ADR-0006 — Gate provider dati esterni

- **Stato:** Proposta (gate aperto)
- **Data:** 2026-12-19
- **Decisione collegata:** §14 di [`plan.md`](../../plan.md)
- **Esito implementazione (framework):** contratto `AnimeProvider`, `ProviderCapabilities`, DTO, registry, `ManualCatalogProvider`, `FakeProvider` e modelli `AnimeExternalRef`/`ExternalRating` implementati (`docs/development/providers.md`). Nessun provider esterno è approvato o registrato: il gate resta aperto. `CATALOG_PROVIDER=fake` è rifiutato in `config/settings/prod.py`.

## Contesto

La v0.1 comprende ricerca e schede anime, voti esterni e ranking dalla community esterna tramite una fonte autorizzata. La ricerca del provider parte in M0 in parallelo alle fondamenta. Il progetto non assume che l'accesso gratuito o l'uso personale rendano automaticamente consentita l'integrazione, né aggira le restrizioni con scraping, mirror o proxy.

Nessun provider è ancora approvato: questo ADR documenta il gate e va aggiornato con l'esito della valutazione.

## Candidati e verifiche

| Fonte | Interesse | Verifiche necessarie | Esito |
|---|---|---|---|
| AniList | Generi, tag, ranking, copertura ampia | Termini API su tracker concorrenti, archiviazione, raccolta dati, immagini | Da valutare |
| MyAnimeList — API ufficiale | Copertura anime, voti community, ranking | Termini API, uso consentito, attribuzione, cache, immagini, quote | Da valutare |
| Kitsu | Catalogo anime | Condizioni d'uso dei dati, copertura, affidabilità, filtri | Da valutare |
| TMDB | Film/serie TV, immagini, voti | Copertura anime, attribuzione, termini API/immagini, filtri | Da valutare |
| Jikan | Interfaccia non ufficiale per dati MAL | Non usare per aggirare l'API ufficiale; diritti sui dati sottostanti incerti | Sconsigliato come fonte primaria |
| Catalogo manuale | Fallback, test, quick-add | Metadati e risorse utilizzabili legittimamente; nessun voto esterno | Fallback disponibile |

## Matrice dati per fonte (da completare nel gate)

Per ciascun campo indicare: utilizzabile in produzione, memorizzabile in DB, TTL massimo, attribuzione, link alla fonte obbligatorio, note.

| Campo | Utilizzabile | Memorizzabile | TTL | Attribuzione/link | Note |
|---|---|---|---|---|---|
| Titolo / titolo originale / sinonimi | Da definire | Da definire | — | — | — |
| Sinossi | Da definire | Da definire | — | — | — |
| Copertina | Da definire | Da definire | — | — | — |
| Generi / tag | Da definire | Da definire | — | — | — |
| Formato, date, episodi, durata, studio | Da definire | Da definire | — | — | — |
| Punteggio esterno, conteggio voti, popolarità | Da definire | Da definire | — | — | — |
| Ranking esterno (globale/filtrato) | Da definire | Da definire | — | — | — |

## Criteri di accettazione del gate

Per essere attivato in produzione il provider deve avere un ADR con: termini e data di consultazione; base d'uso dichiarata senza pretese di consulenza legale; attribuzione; diritti su immagini e metadati; matrice dati compilata; copertura reale di ricerca, ranking e filtri per genere/anno/stato; regole di cache/TTL; quote e limiti; gestione errori e revoca accesso; piano di uscita (export dati utente indipendente dal provider).

Esiti ammessi: **approvato**, **approvato con restrizioni**, **non idoneo**. Il gate parte in M0 e si conclude possibilmente entro M2; se nessuna fonte è idonea, il provider resta disabilitato con feature flag, il fallback manuale + quick-add consente di usare l'app, e l'obiettivo esterno della v0.1 è registrato come rischio aperto, senza simulare la community reale.

## Decisione

**In attesa di valutazione (gate aperto).** Fino alla chiusura:

- l'adapter usa `FakeProvider` deterministico e, per l'uso reale, il fallback `ManualCatalogProvider`;
- nessuna chiamata a provider esterni in produzione e nessun dato esterno persistito;
- l'API e l'UI distinguono "Non disponibile dalla fonte" da 0 e non inventano punteggi.

## Conseguenze

- Lo sviluppo di schema, auth, tracker, catalogo manuale, UI, test e deploy non è bloccato dal gate.
- La chiusura del gate richiede la compilazione della matrice dati e l'aggiornamento di questo ADR con data, esito e condizioni.

## Verifica

- Test che in assenza di provider configurato/abilitato non partano chiamate esterne e l'UI mostri "Non disponibile".
- Test con `FakeProvider` deterministico senza rete.
- Controllo in code review che i campi memorizzati rispettino la matrice dati approvata.
