# AnimeRank — Piano di progetto e specifica funzionale

> **Nome provvisorio:** AnimeRank  
> **Versione del documento:** 1.1 — 18 dicembre 2026  
> **Stato:** proposta rivista per lo sviluppo, non applicazione già implementata  
> **Destinazione:** web app responsive, inizialmente privata, predisposta per più utenti e self-hosting.  
> **Direzione architetturale:** backend Python/Django (dominio, auth, sessioni, admin, API OpenAPI) + frontend Next.js solo di presentazione; PostgreSQL; stesso dominio tramite reverse proxy. Dettagli e vincoli in §13.

### Modifiche principali della versione 1.1

- Passaggio dall'ipotesi Next.js full-stack a **Django + Next.js** con confini vincolanti: Django è l'unico proprietario di dominio, autenticazione, sessioni, admin e API; Next.js non accede al database e non implementa autenticazione (§13, §16).
- Separazione esplicita tra **MVP-A** (privato, catalogo manuale, senza dipendenze esterne) e **MVP-B** (valutazioni e ranking esterni, subordinato al gate provider) (§2, §14).
- Provider esterno trasformato in **gate bloccante con data e ADR**, con fallback manuale e verifica dell'API ufficiale MyAnimeList oltre a Jikan (§14).
- **Walking skeleton** e scope P0 ridotto: admin tramite Django Admin personalizzato, export CSV spostato in P1, stime con incertezza dichiarata (§12, §19, §20).
- Aggiunte: specifiche UX/accessibilità (§5.5), contratto API/errori/cursori (§16.3), ricerca titoli e ciclo di vita dati (§15), auth/sessioni/CSRF (§3.5), backup con gestione chiavi e prove di ripristino (§18.4).
- Aggiunto **registro decisioni (ADR)** e nuovi rischi legati al doppio runtime (§22).

---

## Indice

1. [Visione e obiettivi](#1-visione-e-obiettivi)
2. [Perimetro e priorità](#2-perimetro-e-priorità)
3. [Utenti, ruoli e accessi](#3-utenti-ruoli-e-accessi)
4. [Privacy e condivisione](#4-privacy-e-condivisione)
5. [Interfaccia e navigazione](#5-interfaccia-e-navigazione)
6. [Catalogo ed esplorazione](#6-catalogo-ed-esplorazione)
7. [Tracking personale](#7-tracking-personale)
8. [Valutazioni e recensioni](#8-valutazioni-e-recensioni)
9. [Sistema di ranking](#9-sistema-di-ranking)
10. [Tag, statistiche e discovery](#10-tag-statistiche-e-discovery)
11. [Amicizie e community](#11-amicizie-e-community)
12. [Amministrazione](#12-amministrazione)
13. [Architettura tecnica](#13-architettura-tecnica)
14. [Provider dei dati](#14-provider-dei-dati)
15. [Modello dati](#15-modello-dati)
16. [API interne e contratti](#16-api-interne-e-contratti)
17. [Sicurezza, affidabilità e privacy tecnica](#17-sicurezza-affidabilità-e-privacy-tecnica)
18. [Deployment, backup e manutenzione](#18-deployment-backup-e-manutenzione)
19. [Importazione ed esportazione](#19-importazione-ed-esportazione)
20. [Roadmap e backlog](#20-roadmap-e-backlog)
21. [Test e criteri di accettazione](#21-test-e-criteri-di-accettazione)
22. [Decisioni aperte e rischi](#22-decisioni-aperte-e-rischi)
23. [Riferimenti](#23-riferimenti)

---

## 1. Visione e obiettivi

### 1.1 Idea

Realizzare un **anime tracker personale con un sistema di classifiche molto più flessibile** rispetto a un semplice elenco di anime visti o da vedere. L'app riunisce watchlist, completati, progresso degli episodi, voti personali, valutazioni esterne e ranking generati in base a generi, temi e criteri scelti dall'utente.

Il focus iniziale è un'esperienza individuale, particolarmente utile per scoprire e organizzare anime romance, senza escludere nessun altro genere. In una fase successiva l'app può diventare una piattaforma privata per amici, conservando la stessa base applicativa e lo stesso database.

### 1.2 Obiettivi principali

- Tenere traccia di tutti gli anime che si vogliono vedere, che si stanno guardando e che sono stati completati.
- Assegnare un voto personale a ogni anime e confrontarlo con la valutazione della community esterna (MVP-B, solo con fonte autorizzata; il voto personale e il ranking personale non dipendono da essa).
- Creare classifiche personali e generali, anche per generi o combinazioni di generi.
- Avere il controllo sui propri dati e sui criteri del ranking.
- Rendere possibile la futura condivisione con amici senza riscrivere il backend.
- Mantenere un'interfaccia rapida, elegante, leggibile e utilizzabile da smartphone e desktop.
- Prevedere backup, portabilità e amministrazione fin dall'inizio.

### 1.3 Principi

1. **Personal-first:** il voto dell'utente non viene mai sostituito automaticamente dal voto della community.
2. **Separazione dei dati:** catalogo condiviso, liste e voti appartenenti al singolo account.
3. **Privacy by default:** un account nuovo non rende pubbliche le proprie informazioni personali senza una scelta esplicita.
4. **Provider indipendenti:** i dati dell'utente restano disponibili anche se la fonte esterna cambia o va offline.
5. **Semplicità:** niente microservizi, feed social, chat o sistemi di machine learning nell'MVP. L'architettura Django + Next.js resta un monolite backend con un frontend separato, governata dai confini di §13.5.
6. **Trasparenza:** ogni ranking indica la fonte, i filtri, la data di aggiornamento e il significato della posizione.

### 1.4 Esempi di domande a cui l'app deve rispondere

- Qual è il mio anime romance preferito?
- Quali sono i migliori romance completati, usciti dal 2020 in poi?
- Quali romance mi sono piaciuti più della community?
- Qual è il prossimo anime da guardare nella mia watchlist?
- Quali anime hanno apprezzato di più i miei amici?
- Quali titoli sono ottimi ma poco popolari?
- Quali generi tendo a valutare meglio?

## 2. Perimetro e priorità

Legenda: **P0** = requisito MVP-A; **P0\*** = requisito MVP-B, subordinato al gate provider; **P1** = ampliamento personale; **P2** = condivisione; **P3** = funzionalità evolute.

**Due traguardi distinti:**

- **MVP-A — Privato e indipendente (P0):** catalogo manuale curato, tracking completo, voto personale, ranking personale, dashboard, export JSON, amministrazione tramite Django Admin personalizzato e backup verificati. È utile e completo senza alcuna fonte esterna e si può rilasciare in autonomia.
- **MVP-B — Esterno (P0\*):** aggiunge voto della community esterna e ranking esterno solo dopo il superamento del gate provider (§14.5). Non blocca il rilascio di MVP-A e non va simulato con dati fittizi.

| Funzionalità | Priorità | Note |
|---|---|---|
| Account, login e logout | P0 | Primo account Super Admin; registrazione chiusa; Django proprietario di sessioni e CSRF |
| Catalogo locale manuale e ricerca anime | P0 | Record manuali curati dall'admin; adapter provider fittizio per i test |
| Scheda anime | P0 | Copertina, informazioni, stato personale |
| Watchlist, in visione, completati, in pausa, abbandonati | P0 | Stati mutuamente esclusivi |
| Progresso episodi | P0 | Aggiornamento rapido, atomico e persistente |
| Voto personale decimale | P0 | Facoltativo, scala 1–10, salvato in decimi interi |
| Voto della community esterna | P0* | MVP-B; vincolato alla disponibilità e ai permessi del provider |
| Ranking personale | P0 | Generi, formati, anni, stati, ordinamento e spareggi |
| Ranking community esterna | P0* | MVP-B; ambito e filtri devono essere supportati e dichiarati dalla fonte |
| Preferiti e note personali | P0 | Indipendenti dallo stato di visione |
| Dashboard essenziale | P0 | Liste, riepilogo, scorciatoie |
| Export JSON dei dati propri | P0 | Export CSV in P1; da non rimandare alla fase social |
| Backup e ripristino documentati | P0 | Dump PostgreSQL cifrato, chiave gestita a parte, prova di restore registrata |
| Amministrazione minima (Django Admin + CLI) | P0 | Utenti, ruoli, configurazione, catalogo manuale, audit in sola lettura, salute del sistema |
| Export CSV | P1 | Formato leggibile, con neutralizzazione formule |
| Tag personali e valutazioni secondarie | P1 | Privacy e gestione spoiler |
| Ranking manuale e salvataggio filtri | P1 | Separati dal voto numerico |
| Statistiche avanzate | P1 | Analisi dei gusti, confronti |
| Importazione liste esterne | P1 | Anteprima, associazione, deduplicazione |
| Eventuale UI admin dedicata o API admin JSON | P1 | In P0 l'amministrazione passa da Django Admin |
| Inviti, profili e amicizie | P2 | Registrazione pubblica non necessaria |
| Voti e ranking degli amici | P2 | Solo dati autorizzati |
| Community interna aggregata | P2 | Consenso e soglia anti-identificazione |
| Liste condivise e consigli | P3 | Collaborazione |
| Raccomandazioni personalizzate | P3 | Prima formule semplici, poi optional avanzati |

\* In assenza di una fonte autorizzata, l'app permette comunque il tracking e il ranking personale. Non mostra punteggi esterni inventati, né presenta dati fittizi come reali. Completare l'integrazione con una fonte lecita resta un requisito per dichiarare concluso MVP-B, non MVP-A.

**Non obiettivi dell'MVP:** streaming, download di episodi, gestione manga, monetizzazione, social network generalista, app mobile nativa, copia grafica di portali esistenti, catalogazione non autorizzata dell'intero archivio di un altro servizio.

## 3. Utenti, ruoli e accessi

### 3.1 Modello di account

Ogni utente ha un identificativo stabile indipendente dal nome utente o dall'email. Tutte le risorse personali appartengono a tale identificativo. Anche la prima installazione contiene un account reale: non esiste una modalità in cui le liste sono globali.

Un unico account può svolgere due funzioni: usare normalmente l'app e amministrarla. I privilegi amministrativi non cambiano la titolarità dei contenuti personali.

### 3.2 Ruoli

- **Super Admin:** proprietario della piattaforma; gestisce configurazione, utenti, ruoli, sicurezza, backup e supervisione.
- **Admin:** gestisce gli utenti ordinari, gli inviti e la moderazione dei contenuti pubblici, senza modificare i privilegi di Super Admin.
- **User:** gestisce esclusivamente il proprio account, le proprie liste e le funzionalità social consentite.

| Permesso | Super Admin | Admin | User |
|---|:---:|:---:|:---:|
| Utilizzare tracker, voti e ranking personali | Sì | Sì | Sì |
| Aggiornare le proprie impostazioni | Sì | Sì | Sì |
| Visualizzare contenuti condivisi legittimamente | Sì | Sì | Sì |
| Invitare nuovi utenti | Sì | Sì, se abilitato | No |
| Sospendere / riattivare utenti ordinari | Sì | Sì | No |
| Moderare contenuti pubblici | Sì | Sì | No |
| Modificare ruoli | Sì | No | No |
| Cambiare modalità di registrazione | Sì | No | No |
| Configurare provider e sistema | Sì | No | No |
| Accedere ai log amministrativi | Sì | Limitati alla moderazione | No |
| Gestire procedure di backup | Sì | No | No |
| Modificare voti e liste di un altro utente | No | No | No |
| Consultare liberamente note e liste private altrui | No | No | No |

Un eventuale accesso straordinario a dati privati per assistenza deve essere una funzione distinta, limitata, motivata, autorizzata e registrata. Non fa parte dell'MVP. L'amministratore del server ha comunque tecnicamente accesso al database: non promettere cifratura end-to-end delle informazioni se non viene implementata.

### 3.3 Registrazione

Tre modalità configurabili:

- **PRIVATE:** modalità di default; registrazione disabilitata.
- **INVITE_ONLY:** account creati tramite invito monouso, con scadenza, revoca e verifica server-side. È la scelta consigliata per gli amici.
- **PUBLIC:** registrazione aperta, da introdurre solo dopo abilitazione di verifica email, protezioni antiabuso, moderazione e procedure di gestione dati.

Primo avvio:
1. Avviare database e migrazioni.
2. Eseguire un management command locale di bootstrap Django (`bootstrap_admin`) per creare il proprietario o associargli un'identità.
3. Non distribuire credenziali predefinite, né esporre un wizard pubblico che permetta a un visitatore di diventare amministratore.
4. Bloccare la rimozione o retrocessione dell'ultimo Super Admin attivo, incluse richieste concorrenti.
5. In modalità privata il sito richiede il login anche per Esplora e le API non pubbliche.

### 3.4 Gestione dell'account

Username unico (normalizzato), nome visualizzato, avatar opzionale, preferenza lingua, timezone, privacy e ruolo. L'email non viene mai mostrata a visitatori. Stati: attivo, sospeso, in eliminazione. Una sospensione revoca le sessioni; la riattivazione non riutilizza le vecchie sessioni. Prevedere recupero accesso e cambio credenziali coerenti con il sistema di autenticazione scelto.

### 3.5 Autenticazione, sessioni e CSRF (Django proprietario)

- **Unico proprietario:** identità, credenziali, sessioni, MFA, reset e logout appartengono a Django. Il frontend Next.js non usa Auth.js/next-auth, non conserva token in localStorage e non decide se un utente è autenticato: mostra solo lo stato restituito dall'API.
- **Sessioni:** sessioni Django su database (`SESSION_ENGINE` DB), revocabili server-side; cookie di sessione `Secure`, `HttpOnly`, `SameSite=Lax`, path `/`, nome con prefisso `__Host-` in produzione; durata e scadenza configurabili. Nessun JWT di sessione lato browser.
- **CSRF:** protezione CSRF nativa di Django attiva su ogni richiesta non sicura; il frontend legge il cookie CSRF non HttpOnly e invia `X-CSRFToken`; `CSRF_TRUSTED_ORIGINS` limitato esattamente a `APP_BASE_URL`. Nessuna deroga generale, nessun CORS aperto in produzione.
- **Implementazione:** opzione consigliata da verificare in M0: `django-allauth` in modalità headless (endpoint JSON per login, logout, reset, verifica email, MFA/TOTP, eventuale OIDC). Alternativa: endpoint Django Ninja dedicati sopra l'auth nativa di Django. In entrambi i casi l'API resta sotto `/api/v1` e documentata da OpenAPI.
- **MFA:** TOTP richiesta per il Super Admin in produzione, con codici di recupero salvati come hash; per Admin opzionale, consigliata. Se in M0 la libreria scelta non coprisse MFA, implementarla con libreria mantenuta (es. django-otp) prima del rilascio, non dopo.
- **Revoca immediata:** logout, sospensione, disattivazione, cambio password/reset e cambio ruolo invalidano lato server le sessioni esistenti (logout di tutte le sessioni dell'utente); la richiesta successiva con vecchio cookie riceve 401. La riattivazione non ripristina sessioni precedenti. Test obbligatorio T27.
- **Password e recupero:** hashing moderno tramite Django con Argon2 preferito (libreria mantenuta, nessuna crittografia artigianale); policy ragionevole e messaggi neutri; recupero solo se l'email è configurata e verificata, altrimenti flusso amministrativo documentato.
- **Rate limiting:** login, reset, inviti e operazioni sensibili protetti con `django-axes` e throttle Django Ninja; contatori in PostgreSQL (condivisi tra worker), niente Redis nell'MVP. Risposte 429 con `Retry-After`; soglie configurabili e testate.
- **Bootstrap:** un management command locale (`bootstrap_admin`) crea il primo Super Admin con password scelta o link monouso a scadenza; nessuna credenziale predefinita, nessun wizard pubblico. Il comando rifiuta di operare se esiste già un proprietario senza conferma esplicita.
- **Protezione dell'ultimo amministratore:** la retrocessione/sospensione/eliminazione dell'ultimo Super Admin attivo è bloccata in transazione con lock sulla riga (`select_for_update`) e testata anche con richieste concorrenti; l'operazione passa da service dedicati, non da semplici modifiche dirette in admin.

## 4. Privacy e condivisione

### 4.1 Livelli di visibilità

- **PRIVATE:** solo il titolare.
- **FRIENDS:** titolare e amicizie accettate, purché non bloccate.
- **PUBLIC:** utenti autenticati autorizzati a consultare la piattaforma. Non equivale necessariamente a indicizzazione sul web pubblico.

| Dato | Default raccomandato | Configurabile in P2 |
|---|---|---|
| Profilo (nome e avatar) | Privato, ricercabile solo su scelta | Sì |
| Voti individuali | Privato | Sì |
| Completati / in visione | Privato | Sì |
| Watchlist | Privato | Sì |
| Statistiche | Privato | Sì |
| Recensioni | Privato | Sì |
| Ranking personalizzati | Privato | Sì |
| Note personali e tag privati | Privato | No nell'MVP |
| Email, credenziali, sessioni | Privato | No |
| Contributo al voto aggregato interno | Disattivato | Sì, scelta separata |

Quando viene attivata la modalità amici, si possono suggerire impostazioni FRIENDS all'utente, ma non applicarle a sua insaputa. Le impostazioni di una singola recensione possono essere più restrittive delle impostazioni generali del profilo.

### 4.2 Visibilità delle valutazioni

Una scheda anime può presentare fino a quattro valori chiaramente distinti:

| Valutazione | Origine | Quando appare |
|---|---|---|
| Il mio voto | Singolo account | Se presente, altrimenti Non valutato |
| I miei amici | Voti individualmente visibili degli amici accettati | Almeno 1 voto visibile; mostra conteggio e, a richiesta, i nomi autorizzati |
| Community interna | Media di voti per i quali l'utente ha abilitato il contributo aggregato | Dopo attivazione social e raggiungimento soglia minima |
| Community esterna | Fonte catalogo autorizzata | Punteggio disponibile con nome della fonte e aggiornamento |

I nomi e i voti dei singoli utenti non diventano pubblici solo perché il loro voto è incluso nella media aggregata. La soglia proposta per mostrare statistiche aggregate pubbliche è 5 contributori distinti; sotto soglia: dati insufficienti. Tale soglia riduce il rischio di identificazione, ma non garantisce anonimato: applicare limiti alle interrogazioni ripetute, evitare aggregati troppo granulari e non consentire agli utenti di ricostruire voti privati sottraendo gruppi quasi identici.

### 4.3 Regole di autorizzazione

- Il backend verifica sessione, proprietà e visibilità a ogni richiesta, prima di selezionare i dati.
- Richiesta di amicizia pendente non conferisce accesso.
- La rimozione o il blocco di un amico revoca immediatamente l'accesso, incluse cache e link non pubblici.
- Una classifica privata non deve rivelare i titoli o i voti attraverso anteprime, statistiche, esportazioni, risultati di ricerca o notifiche.
- Un aggregato personalizzato su amici deve essere calcolato solo sui voti effettivamente leggibili dal richiedente; non deve usare consultazioni privilegiate.
- L'eliminazione o revoca del contributo aggregato impone l'aggiornamento delle statistiche.
- Valori sconosciuti o non autorizzati non sono equivalenti a 0.

## 5. Interfaccia e navigazione

### 5.1 Struttura

| Schermata | Percorso indicativo | Contenuto |
|---|---|---|
| Login | /login | Accesso e recupero |
| Dashboard | / | Ultimi aggiornamenti, prossimi episodi, riepilogo |
| Esplora | /explore | Ricerca, generi, stagioni, filtri |
| Dettaglio anime | /anime/[id] | Info, valutazioni e azioni rapide |
| Le mie liste | /library | Tutti gli stati di visione e preferiti |
| Ranking | /rankings | Fonte, generi, filtri e classifica |
| Lista personalizzata | /collections/[id] | Ranking manuale o filtro salvato |
| Statistiche | /stats | Distribuzione dei voti, generi e attività |
| Impostazioni | /settings | Account, privacy, import/export |
| Community (P2) | /community | Amici, inviti, ricerca profili |
| Profilo condiviso (P2) | /users/[username] | Contenuti consentiti |
| Admin | /admin/ | Django Admin personalizzato: controllo di piattaforma |

Le route Next.js sono solo presentazione: controllo di accesso, ruoli e visibilità sono applicati da Django a ogni richiesta API. Le pagine possono essere renderizzate lato server (Server Components) o lato client, ma non contengono logica di dominio né accesso diretto al database. `/admin/` è servito da Django, non è una pagina Next in P0.

### 5.2 Direzione visiva proposta

- Dark mode di default, tema chiaro opzionale.
- Sfondo blu antracite, superfici grigio-blu, accento viola/lavanda; verde per stato completato.
- Copertine in formato verticale, fallback coerente quando non disponibili.
- Sidebar desktop e navigazione mobile compatta.
- Layout originale: priorità a classifiche, azioni rapide, filtri persistenti e leggibilità; non copiare il layout di MyAnimeList o AniList.
- Visualizzazione griglia (copertine grandi), lista (densità alta), tabella ranking.
- Contrasto adeguato, focus da tastiera, label accessibili, testo ridimensionabile; stato non indicato soltanto dal colore.
- I testi dei generi possono essere tradotti in italiano, mantenendo identificatori stabili per filtri e import.

### 5.3 Dashboard

Moduli essenziali:
- In visione: ultimi anime aggiornati, numero di episodi visti, pulsante +1.
- Prossimi dalla watchlist: priorità configurabile o inserimento più recente.
- Conteggi: completati, in visione, pianificati, voto medio dei valutati.
- Top personale per genere preferito (es. Romance).
- Collegamenti rapidi a ranking, aggiungi anime, export.

### 5.4 Dettaglio anime

Visualizzazione proposta:

- Copertina, titolo visualizzato, titolo originale, formato, anno, stato di pubblicazione, durata, generi, sinossi e studio (se disponibili).
- Valutazione personale sempre distinta dalle valutazioni esterne.
- Stato nella propria lista, progresso, +1 episodio, voto, preferito, note.
- Dettaglio valutazioni secondarie e tag (P1).
- Amici che guardano il titolo, solo se autorizzati (P2).
- Link alla fonte e aggiornamento metadati.

L'interfaccia deve prevedere skeleton di caricamento, assenza di risultati, dati parziali, errori recuperabili e messaggio chiaro quando il provider non risponde.

### 5.5 Specifica UX e accessibilità minima

- **Wireframe prima del codice (M0):** Dashboard, Dettaglio anime, Ranking, Le mie liste e Login in due varianti, desktop (≥1280 px) e mobile (360 px), con stati: caricamento (skeleton), vuoto, errore recuperabile, conflitto di versione, provider non disponibile/dato scaduto, sessione scaduta. I wireframe sono il riferimento per le review e per gli E2E.
- **Accessibilità:** obiettivo WCAG 2.2 livello AA; test automatico axe-core in CI sulle schermate principali; navigazione completa da tastiera con focus visibile; dialoghi con focus trap e ripristino del focus; touch target ≥ 44×44 px su mobile; contrasto verificato su tema scuro e chiaro; testo ridimensionabile al 200%; nessuna informazione veicolata dal solo colore.
- **Aggiornamenti ottimistici:** +1 episodio e voto aggiornano subito la UI, con annuncio `aria-live` e rollback automatico + messaggio leggibile in caso di errore o 409. Dopo la risposta, lo stato del server resta l'unica verità.
- **Movimento e preferenze:** rispettare `prefers-reduced-motion` (disattivare animazioni non essenziali) e `prefers-color-scheme` come default iniziale del tema, salvo scelta esplicita dell'utente.
- **Copy italiano definito:** messaggi per 401 ("Sessione scaduta: accedi di nuovo"), 409 versione ("Questo titolo è stato aggiornato in un'altra scheda: ricarica per applicare la modifica"), dato esterno mancante ("Non disponibile dalla fonte"), dato scaduto ("Ultimo aggiornamento: data — fonte non raggiungibile"), provider offline, export in corso/completato, rate limit ("Troppi tentativi: riprova tra N minuti"). Il frontend mappa i codici errore stabili del backend, non mostra messaggi grezzi.
- **Stati dati:** skeleton con struttura coerente al contenuto; empty state con azione primaria; "Non disponibile" distinto da 0 e da "Non valutato"; badge della fonte e data di aggiornamento su ogni valore esterno; posizione di ranking sempre accompagnata da numero risultati e ambito.
- **Form e validazione:** label esplicite, errori inline associati al campo, blocco del doppio submit durante le mutazioni, valori decimali accettati con virgola o punto e convertiti lato backend con `Decimal`; niente fiducia nella validazione client.
- **Performance percepita:** richieste di lettura aggregate nei Server Components di Next; nessun waterfall di fetch evitabile; skeleton immediato; prestazioni misurate, non dichiarate.

## 6. Catalogo ed esplorazione

### 6.1 Ricerca e schede

Ricerca per titolo italiano/inglese/originale, romanizzato e sinonimi disponibili. Trim della query, debounce lato client, paginazione lato server, nessuna richiesta per ogni singolo tasto. Risultati con titolo, copertina, anno, formato, stato e valutazione esterna disponibile.

L'utente aggiunge una scheda alla propria lista con un'azione esplicita. Il backend risolve l'identità dell'anime e impedisce duplicati per lo stesso riferimento provider. L'aggiunta non duplica i metadati per ogni utente.

### 6.2 Filtri

- Uno o più generi, modalità AND (tutti) oppure OR (almeno uno).
- Anime in una determinata fascia di anni o stagione.
- Formato: TV, film, OVA, ONA, special, altro/sconosciuto.
- Stato di pubblicazione: in corso, concluso, annunciato, altro/sconosciuto.
- Numero di episodi (intervallo).
- Durata episodi (intervallo).
- Valutazione minima personale o esterna, esplicitamente selezionata.
- Popolarità e numero di voti, se forniti.
- Stato personale: da guardare, in visione, completato, in pausa, abbandonato, non in lista.
- Escludi anime già visti.
- Tag personali e filtri per spoiler (P1).

Non confondere stato di pubblicazione dell'anime con stato della visione dell'utente.

### 6.3 Stagioni e franchise

Unità base del catalogo: una specifica opera o stagione, come identificata dal provider (non l'intero franchise). Una serie può avere stagioni, film e special distinti. Collegamenti prequel/sequel opzionali; aggregazione a livello franchise P3. Filtri temporali basati su anno/stagione di prima uscita, non sulla data in cui l'utente ha visto il titolo.

## 7. Tracking personale

### 7.1 Stati

| Stato | Chiave | Significato |
|---|---|---|
| Da guardare | PLANNING | Watchlist |
| In visione | WATCHING | Visione attiva |
| Completato | COMPLETED | Visione terminata |
| In pausa | PAUSED | Interruzione temporanea |
| Abbandonato | DROPPED | Visione interrotta volontariamente |

Assenza dalla lista = nessun record personale; non è uno stato fittizio. Preferito è un flag indipendente. Priorità watchlist proposta: bassa, normale, alta; ordinamento per priorità e data.

### 7.2 Transizioni e progresso

- Da qualsiasi stato l'utente può passare a un altro, con conferma quando necessario.
- Da PLANNING, il primo episodio visto può spostare l'anime in WATCHING e registrare la data di inizio, se non impostata.
- Progresso intero non negativo. Se il totale è noto, non superarlo; se viene corretto dal provider, segnalare l'incoerenza senza distruggere dati personali.
- Se il totale è sconosciuto, visualizzare ad esempio 7/?; non imporre il completamento.
- Al raggiungimento del totale noto mostrare conferma di completamento, non completare titoli ancora in corso automaticamente.
- Quando si sceglie COMPLETED, proporre l'allineamento al totale noto e impostare la data di fine se mancante. Per anime in corso avvisare prima di marcare completato.
- Modifica manuale delle date e del progresso con validazione coerente; segnala le eccezioni storiche.
- Il voto è facoltativo e può essere modificato, anche dopo il completamento.
- Azioni concorrenti +1 devono essere atomiche; supportare idempotenza per retry e non contare due volte la stessa azione.
- Rewatch/cronologia dei singoli cicli di visione: P1/P3. Nell'MVP l'utente aggiorna un solo record corrente; avvisare prima di resettare il progresso.
- Rimozione dalla lista: conferma se comporta perdita di voti, note, tag o presenza in ranking manuali. Esportazione preventiva disponibile.

### 7.3 Lista personale

Ricerca interna; tab per stato; sort per titolo, voto, data aggiunta, ultima modifica, progresso; modifica rapida; paginazione. Aggiungere azioni multiple solo dopo aver verificato autorizzazioni e comportamento delle modifiche di massa. Note private in testo semplice con limite di lunghezza; recensioni condivisibili distinte dalle note.

## 8. Valutazioni e recensioni

### 8.1 Voto principale

Proposta: scala **1,0–10,0**, passo 0,1. Memorizzare un intero 10–100 (es. 9,5 = 95) per evitare errori di precisione. null = non valutato. Il valore 0 non indica una valutazione assente.

La scala può essere modificata a livello di interfaccia prima dello sviluppo, ma il formato interno resta unico. Il voto personale è indipendente dai voti secondari; l'utente è libero di dare un voto a sentimento.

L'API accetta il voto come decimale JSON con al massimo una cifra decimale (es. `9.5` o `"9,5"` normalizzato dal client); il backend lo converte con `Decimal` in intero in decimi e rifiuta valori non rappresentabili, fuori scala o con più di un decimale. Il formato interno in decimi è l'unico memorizzato e restituito in lettura come decimale equivalente.

### 8.2 Valutazioni secondarie (P1)

| Criterio | Applicabilità |
|---|---|
| Trama | Tutti |
| Personaggi | Tutti |
| Animazione | Tutti |
| Colonna sonora | Tutti |
| Coinvolgimento emotivo | Tutti |
| Sviluppo della relazione romantica | Romance o tag pertinente |
| Finale | Anime valutabili dall'utente, con flag spoiler |

Ogni valore è facoltativo e usa la stessa scala. Media dei soli criteri compilati = somma / numero di criteri compilati. Per tre voti 8,0, 9,5, 9,0 la media è 8,83 (mostrata a una o due cifre decimali). La media non sovrascrive il voto personale. In futuro: pesi personalizzati non negativi, con almeno un criterio presente di peso positivo.

### 8.3 Voti esterni e confronti

Normalizzare nella scala 0–10 rispettando la scala effettiva del provider; conservare fonte, valore originale, numero voti (se presente) e timestamp. Un punteggio da 0 a 100 di 87 viene visualizzato come 8,7. Punteggio mancante = non disponibile. Non confondere popolarità, percentuale positiva e media rating.

Differenza personale = voto personale − voto esterno. Esempio: 9,5 − 8,3 = +1,2. Positiva = più apprezzato rispetto alla community. Negativa = meno apprezzato. Non rappresenta una misura scientifica di qualità.

### 8.4 Recensioni

Nell'MVP semplici note private. P1: testo di recensione separato, modificabile, con etichetta spoiler e privacy; P2: condivisione. Evitare HTML non sanificato. Non pubblicare note personali automaticamente.

## 9. Sistema di ranking

### 9.1 Tipi

| Ranking | Universo | Score |
|---|---|---|
| Personale | Anime valutati dall'utente | Voto personale |
| Community esterna | Catalogo coperto dalla fonte, secondo filtri | Score esterno |
| Amici (P2) | Anime con voti degli amici visibili al richiedente | Media dei voti consentiti |
| Community interna (P2) | Anime con voti autorizzati all'aggregazione | Media o score ponderato |
| Criterio specifico (P1) | Anime con criterio compilato | Voto secondario |
| Manuale (P1) | Anime scelti dall'utente | Posizione stabilita dall'utente |
| Sopra/sotto community (P1) | Anime con voto personale ed esterno disponibili | Differenza tra i punteggi |
| Hidden gems (P1) | Titoli con score esterno e basi statistiche sufficienti | Voto esterno alto e popolarità bassa secondo filtri espliciti |

La vista esterna deve indicare se rappresenta l'intero universo supportato dal provider o solo un sottoinsieme (es. titoli in cache/in lista). Non chiamare "Top anime di sempre" una classifica calcolata sui soli risultati della pagina corrente o sui titoli salvati localmente.

### 9.2 Logica dei ranking automatici

1. Selezionare l'universo coerente con fonte, identità dell'utente e permessi.
2. Applicare tutti i filtri, prima della paginazione.
3. Calcolare lo score sulla scala appropriata; escludere dal ranking valori null, includendo se utile una sezione Non valutati separata.
4. Ordinare per score numerico decrescente senza arrotondare prima del confronto.
5. Risolvere le parità in modo stabile: per i ranking aggregati numero di voti decrescente, poi titolo alfabetico normalizzato, poi ID; per il personale titolo normalizzato e ID. Invertire solo il criterio principale per ordinamento crescente.
6. Applicare paginazione stabile e mostrare numero risultati, posizione, fonti, eventuali limiti.

Proposta per la prima versione: posizioni sequenziali (1, 2, 3) anche a parità di voto; indicare visivamente il punteggio uguale. Ordinamento di spareggio non implica preferenza personale. La preferenza fra titoli con lo stesso voto si esprime con un ranking manuale. Un futuro toggle potrà mostrare ex aequo.

Posizione globale vs filtrata: la posizione #1 della categoria Romance è calcolata dopo i filtri Romance e non è necessariamente #1 globale.

### 9.3 Esempio dimostrativo

Dati fittizi, solo per validare la logica di ordinamento.

| Anime | Generi | Mio voto | Esterno |
|---|---|---:|---:|
| Titolo A | Romance, Comedy | 9,5 | 8,5 |
| Titolo B | Romance, Drama | 8,8 | 8,9 |
| Titolo C | Romance, Comedy | 9,2 | 9,0 |
| Titolo D | Fantasy, Adventure | 9,4 | 9,3 |

- Filtro Romance + personale: A, C, B.
- Filtro Romance + esterno: C, B, A.
- Filtro Romance AND Comedy + personale: A, C.
- Filtro Romance OR Fantasy + personale: A, D, C, B.
- Filtro Sopra community + Romance: A (+1,0), C (+0,2), B (−0,1); se il filtro richiede strettamente > 0, B è escluso.

### 9.4 Stabilità degli aggregati

In P2, mostrare sempre numero di contributori e media semplice. Per il ranking interno, opzionalmente utilizzare un punteggio bayesiano:

**score = (v × R + m × C) / (v + m)**

- v = numero di voti autorizzati del titolo.
- R = media del titolo.
- C = media di riferimento del medesimo universo di voti eleggibili.
- m = peso di regolarizzazione configurabile, proposto 10.

Esempio: 6 voti con media 9,5, media globale 8,0, m = 10 → score = 8,5625. Il punteggio ponderato evita che pochi voti perfetti dominino automaticamente; la UI mostra comunque media reale 9,5 e 6 voti. Solo voti eleggibili nella stessa definizione di aggregazione; i titoli sotto soglia non vengono materializzati come dati pubblici. Per gli amici usare inizialmente la media semplice dei soli voti visibili, con conteggio, senza confonderla con il punteggio ponderato della community.

### 9.5 Ranking manuali e filtri salvati (P1)

Due tipi separati:
- **Dinamico:** salva la configurazione dei filtri e della fonte; i risultati cambiano automaticamente.
- **Manuale:** contiene anime scelti, ordinabili drag-and-drop e comandi accessibili su/giù; l'ordine non cambia quando cambia il voto.

Campi: titolo lista, descrizione, owner, visibilità, ordinamento o configurazione filtri versionata. Esempi: "Top romance di sempre", "Comfort anime", "Top 10 finali romantici". Nessun limite artificiale ai 10 elementi; permettere listati personalizzati. Aggiornare le posizioni in transazione e rifiutare modifiche concorrenti obsolete con versione della lista.

## 10. Tag, statistiche e discovery

### 10.1 Tag personali (P1)

- Tag privati creati dall'utente, nome e colore opzionale, univoci per owner con normalizzazione.
- Esempi: slow burn, happy ending, comfort anime, relazione realistica, ambientazione scolastica, romance maturo, da riguardare.
- Etichetta spoiler: nascondere il contenuto per default nelle viste di condivisione; tag personali restano privati nell'MVP e P1.
- Filtrare e creare ranking dinamici per tag; modifica e rimozione del tag non eliminano anime.
- Generi/temi esterni e tag personali devono essere distinti visivamente e a livello dati.

### 10.2 Statistiche

| Metrica | Definizione |
|---|---|
| Completati | Conteggio record in stato COMPLETED |
| In watchlist / visione / pausa / abbandonati | Conteggio per stato |
| Episodi visti | Somma del progresso corrente; esclude rewatch non tracciati |
| Tempo visto stimato | Progresso × durata nota; esplicitare titoli senza durata e natura stimata |
| Voto medio | Media dei soli voti personali non null |
| Distribuzione voti | Istogramma dei voti personali |
| Generi preferiti | Media e conteggio di anime valutati per genere; un titolo multigenere contribuisce a ciascuno |
| Genere più visto | Conteggio di anime completati per genere |
| Sopra/sotto community | Distribuzione delle differenze per titoli con entrambe le valutazioni |
| Attività mensile | Completamenti e cambi di stato da eventi realmente registrati |
| Tempo medio di completamento | Differenza tra date note di inizio e fine; escludere dati mancanti |

Evitare di sommare le barre dei generi come se fossero anime univoci. Per classifiche dei generi basate sulla media mostrare almeno il conteggio e, come impostazione iniziale, richiedere 3 titoli valutati. P1 aggiunge grafici e intervalli temporali.

I confini di giorno, mese e anno per attività e statistiche temporali usano la timezone IANA dell'utente (con fallback UTC), non la timezone del server o del database. I conteggi "visti" e le medie sono calcolati dal backend — mai nel frontend — e i titoli senza durata sono esclusi dal tempo stimato anziché trattati come zero.

### 10.3 Discovery avanzata (P3)

- Hidden gems: punteggio alto, numero minimo di voti esterni e soglia di popolarità selezionabile.
- Mood: selezioni tramite tag disponibili autorizzati, non inferenze arbitrarie.
- Suggerimenti basati su generi/tag valutati positivamente, esclusione dei già visti, diversificazione.
- "Prossimo anime": sort della watchlist per priorità, genere, durata o voto esterno.
- Spiegazione della raccomandazione (es. "Romance + Comedy, generi che valuti spesso positivamente").
- Iniziare con formule deterministiche; un motore ML non è necessario.

## 11. Amicizie e community

Da attivare solo in P2.

### 11.1 Flusso amicizia

1. Ricerca per username o invito condivisibile secondo privacy profilo.
2. Invia richiesta di amicizia.
3. Destinatario accetta o rifiuta.
4. Dopo accettazione, entrambe le persone leggono i contenuti autorizzati FRIENDS.
5. Possibilità di rifiutare, annullare, rimuovere o bloccare.
6. Il blocco impedisce nuove richieste e revoca immediatamente la visibilità derivante dall'amicizia.

Una relazione unica per coppia canonica di utenti; vietate auto-amicizie, duplicati e richieste in direzioni opposte pendenti. Rate limit e messaggi neutri per evitare enumerazione account.

### 11.2 Funzioni social

- Ranking amici e dettaglio delle valutazioni visibili.
- Profilo consultabile con liste/ranking condivisi e impostazioni privacy.
- Confronto tra voti su titoli valutati da entrambi, con numero di titoli in comune.
- Invio consigli testuali su anime, senza chat generica (P3).
- Watchlist condivise con ruoli proprietario/editor/lettore (P3).

### 11.3 Affinità (P3)

Indicatore illustrativo: 100 × (1 − MAE / 9), dove MAE è la media delle differenze assolute tra voti sulla scala 1–10, per titoli visibili valutati da entrambi. Limitare a 0–100; mostrare solo con almeno 5 titoli in comune. Non rappresenta una previsione psicologica o una garanzia di gusti simili. Non utilizzare dati privati non autorizzati.

## 12. Amministrazione

### 12.1 Amministrazione P0: Django Admin personalizzato + CLI

In P0 il pannello amministrativo è **Django Admin**, servito da Django su `/admin/` (stesso dominio, sessioni e MFA dell'applicazione). Non si costruisce una UI admin in Next.js né una API admin JSON dedicata: eventuali `/api/v1/admin/*` e una UI dedicata sono P1, solo se Django Admin si rivelerà insufficiente.

- **Accesso e permessi:** Super Admin = superuser; Admin = gruppo staff con permessi limitati (utenti ordinari, in P2 inviti e moderazione). Nessun accesso a configurazione di sistema, ruoli o backup. MFA TOTP obbligatoria per il Super Admin in produzione; sessioni revocate su sospensione/cambio ruolo. Le azioni amministrative passano da service function testate, non da editing diretto di campi sensibili.
- **Dashboard:** template admin con conteggi (account attivi/sospesi, titoli del catalogo locale, ultimi errori di integrazione), stato DB e stato dell'ultimo backup letto da un registro sicuro.
- **Utenti:** ricerca, stato, sospensione/riattivazione (con logout di tutte le sessioni), revoca sessioni, assegnazione ruolo solo Super Admin; blocco dell'ultimo Super Admin attivo anche su richieste concorrenti; conferma e audit per azioni rischiose; gerarchia (Admin non modifica Super Admin o altri Admin).
- **Configurazione:** modalità registrazione, provider attivo, feature flag, opzioni compatibili con i termini del provider; campi validati e modifiche registrate in audit; nessun segreto mostrato in chiaro (solo stato configurato/non configurato).
- **Catalogo locale:** creazione/modifica record manuali, correzione di associazioni e duplicati, merge con conferma, invalidazione cache consentita; nessuna modifica massiva non tracciata.
- **Audit:** append-only (nessun update/delete da admin né dall'ORM applicativo; permessi solo lettura/aggiunta, eventuale trigger DB a protezione). Campi: actor, azione, risorsa, esito, timestamp, request id; esclusi segreti, note personali, token e corpi di richieste sensibili. Retention configurabile e documentata.
- **Privacy nel pannello:** i modelli con dati personali (user_anime con note e voto, recensioni, collezioni private, preferenze) non sono registrati nell'admin oppure lo sono solo in forma redatta/aggregata; un Admin non può modificarli. Il pannello non è un lettore indiscriminato dei dati personali. L'operatore del server mantiene l'accesso tecnico al DB: non promettere cifratura end-to-end.
- **Backup:** stato ultimo backup, data/ora ed esito dell'ultima prova di restore; il restore avviene solo da CLI/documentazione su ambiente isolato, mai da endpoint web.

P2: gestione inviti, moderazione di contenuti pubblici, report di abuso, eventuali notifiche.

Operazioni tecniche di DB e backup restano riservate agli operatori del server e protette separatamente dalle sessioni web; i file statici dell'admin sono serviti da proxy/Whitenoise dopo `collectstatic`.

## 13. Architettura tecnica

### 13.1 Stack proposto (direzione accettata; dettagli M0 da confermare via ADR)

| Livello | Scelta | Motivazione |
|---|---|---|
| Backend, dominio, auth, admin | Python + Django (versione LTS corrente verificata) | Auth, sessioni, permessi, CSRF, admin, ORM e migrazioni inclusi e mantenuti |
| API interne | Django Ninja (schema Pydantic) con OpenAPI generato e versionato | API tipizzate, validazione, documentazione e generazione client |
| Database / migrazioni | PostgreSQL + Django ORM e migrazioni Django | Relazioni, vincoli, aggregazioni, ricerca full-text/trigram |
| Frontend / UI | Next.js + TypeScript, App Router | UI moderna e accessibile; solo presentazione e SSR, nessuna logica di dominio |
| UI kit | Tailwind CSS + componenti shadcn/ui personalizzati | Interfaccia originale, coerenza e accessibilità |
| Client API frontend | Client TypeScript generato da OpenAPI (`openapi-typescript` + `openapi-fetch` o equivalente) | Contratto unico, niente tipi duplicati a mano |
| Validazione | Pydantic/Django Ninja lato server; eventuale validazione client solo per UX | Enforcement sempre lato server; nessuno schema duplicato come fonte di verità |
| Background job | Management command + cron/scheduler container (Django-Q2, Huey, Procrastinate o equivalente solo se necessario) | Semplicità; niente Redis in MVP salvo necessità dimostrata |
| Test | pytest + pytest-django + factory_boy, Playwright E2E, PostgreSQL reale (Testcontainers o servizio Compose), axe-core, contract/drift check OpenAPI | Copertura backend, integrazione, E2E e contratto |
| Runtime | Python supportato dalla versione Django scelta + Node.js LTS compatibile con Next.js | Stabilità e portabilità |
| Packaging | `uv` (o equivalente) con lockfile Python + pnpm/npm con lockfile Node | Build riproducibili |
| Deployment | Docker Compose: proxy, `web` (Next.js), `api` (Django), `db` (PostgreSQL), worker opzionale; solo il proxy esposto | Self-hosting riproducibile |

Verificare prima di installare le versioni correnti e la compatibilità tra Django, Django Ninja, `django-allauth`/MFA, Next.js, client OpenAPI generato e runtime. Non assumere che una particolare modalità di auth, sessione o generatore sia supportata da una versione senza leggere la documentazione. La scelta Django + Next.js è un'architettura a due runtime: i vincoli in §13.5 esistono per non far crescere la complessità.

### 13.2 Architettura logica

```mermaid
flowchart TD
    B[Browser desktop / mobile] --> R[Reverse proxy HTTPS stesso dominio]
    R -->|"/ e pagine UI"| W["Next.js frontend - solo UI e SSR"]
    R -->|"/api/v1, /admin, /static"| A["Django API + auth + admin"]
    W -->|"API interna per letture SSR, cookie inoltrato"| A
    A --> G[Sessioni, CSRF, autorizzazione]
    A --> T["Servizi di dominio: tracking, ranking, statistiche, export"]
    G --> DB[(PostgreSQL)]
    T --> DB
    T --> P[Adapter provider catalogo]
    P --> E[API esterna autorizzata]
    P --> C[Cache ammessa dal provider]
    C --> DB
    A --> J[Worker / scheduler opzionale]
    J --> DB
    DB --> K[Backup cifrati, chiave gestita a parte]
```

- **Stesso dominio tramite reverse proxy:** `/api/v1/*`, `/admin/*` e `/static/*` vanno a Django; tutto il resto va a Next.js. Cookie di sessione e CSRF sono same-origin: nessun CORS aperto in produzione, nessun `SameSite=None`, nessun token in localStorage.
- **Next.js non accede al database**, non chiama i provider esterni, non detiene segreti e non implementa autenticazione. Per il rendering SSR legge l'API Django su rete interna inoltrando il cookie dell'utente, mai credenziali di servizio o impersonificazione.
- **Unica superficie di mutazione:** l'API Django Ninja. Le mutazioni partono dal browser verso `/api/v1` con `X-CSRFToken`; le Server Actions/route handler di Next, se usate, sono solo glue di presentazione e non contengono regole di dominio. Le regole di autorizzazione stanno esclusivamente in Django.
- **Contratto:** schema OpenAPI generato da Django e committato; la CI rigenera il client TypeScript e fallisce se il diff è non vuoto. Modifiche breaking solo con incremento di versione (`/api/v2`) o strategia additive documentata.
- **Sviluppo locale:** un reverse proxy locale (o `rewrites` di Next dev) espone frontend e API sullo stesso host; `CSRF_TRUSTED_ORIGINS` e `ALLOWED_HOSTS` contengono solo l'origine configurata, mai wildcard.
- **Sicurezza del browser:** Next imposta CSP con nonce e header di sicurezza per le pagine; Django imposta header, cookie e protezione CSRF per API/admin. Le immagini dei provider sono servite tramite proxy/allowlist, non tramite fetch arbitrario di URL forniti dall'esterno.
- **Monolite modulare Django:** nessun microservizio; le app Django separano domini e condividono servizi. Worker/scheduler solo quando cleanup, aggiornamenti provider o aggregati lo richiedono.
- **Identificativi interni indipendenti dai provider:** provider sostituibile senza migrare voti o liste.

### 13.3 Struttura repository proposta

```text
anime-rank/
  backend/
    manage.py
    pyproject.toml
    config/
      settings/            # base, local, test, prod
      urls.py
      asgi.py
      wsgi.py
    apps/
      accounts/            # utenti, ruoli, sessioni/bootstrap, inviti (P2)
      catalog/             # anime, titoli, refs, generi, provider adapter, cache
      library/             # user_anime, tracking, progresso, note
      ratings/             # voti personali, criteri P1, recensioni P1
      rankings/            # filtri, score, spareggi, collezioni
      stats/               # statistiche personali
      social/              # P2/P3: amicizie, blocchi, inviti, aggregati
      ops/                 # audit, impostazioni, health, stato backup
    api/                   # router Ninja, schemi Pydantic, auth, error envelope
    tests/
      unit/
      integration/
      concurrency/
  frontend/
    src/
      app/
        (auth)/            # login, recupero
        (app)/             # dashboard, esplora, library, rankings, stats, settings
      components/
        anime/
        tracking/
        rankings/
        ui/
      features/            # composizione UI per dominio, nessuna regola di dominio
      lib/
        api/
          generated/       # client TypeScript generato da OpenAPI
          client.ts
      styles/
    e2e/
  docs/
    adr/
  scripts/
    backup/
    restore-check/
  backend/openapi.yaml     # generato da Django, committato per il diff check
  compose.yaml
  Caddyfile
  .env.example
  README.md
```

### 13.4 Gestione stato e caching

URL query params per filtri condivisibili (esclusi valori sensibili), stato locale UI per interazioni, dati persistenti sul DB. Eseguire modifiche ottimistiche solo con annullamento su errore e invalidazione della vista. Query personalizzate non devono essere salvate in cache condivise: risposte personali con `Cache-Control: private, no-store`, fetch SSR di Next non cachati per dati privati, nessuna cache condivisa di pagine autenticate. La cache dei metadati provider vive solo nel backend (DB) con scadenze e chiavi conforme alle policy. La UI non duplica stato di dominio: dopo ogni risposta fa riferimento ai dati restituiti dall'API.

### 13.5 Confini vincolanti Django–Next.js

Queste regole sono parte dell'architettura e vanno verificate in code review; sono ciò che permette di usare Django e Next.js insieme senza trasformare il progetto in due backend:

1. **Identità e sessioni solo in Django.** Nessun Auth.js/next-auth, nessun cookie di sessione emesso da Next, nessuna decisione di autorizzazione basata sullo stato React. Le route protette di Next sono comodità di navigazione: ogni richiesta di dati è autorizzata da Django.
2. **Dati e dominio solo in Django.** Next non importa driver PostgreSQL/ORM, non legge il DB e non chiama provider esterni. Se una logica serve a più schermate o decide cosa un utente può vedere/modificare, vive in Django.
3. **Mutazioni solo via API Django.** Il browser invia mutazioni a `/api/v1/...` con cookie di sessione e header CSRF; Next Server Components fanno letture SSR tramite `INTERNAL_API_URL` inoltrando il cookie dell'utente. Nessuna server action Next scrive dati aggirando l'API.
4. **Contratto generato.** Tipi e client frontend derivano da OpenAPI; nessun tipo di risposta scritto a mano duplicato. La CI esegue il drift check e fallisce su schema non aggiornato.
5. **Stessa origine.** In produzione e staging cookie e API condividono il dominio tramite reverse proxy; CORS non è necessario. In sviluppo l'origine locale è una sola e configurata esplicitamente.
6. **Nessun segreto nel frontend.** `DJANGO_SECRET_KEY`, `DATABASE_URL`, `CATALOG_API_KEY`, credenziali SMTP/provider e simili esistono solo nel container `api`/worker. Solo variabili `NEXT_PUBLIC_*` strettamente pubbliche arrivano al browser.
7. **Immagini e URL remoti controllati.** `next/image` usa `remotePatterns` limitati all'host del proxy immagini dell'app; il proxy applica allowlist di host, blocco IP privati/loopback/link-local, limiti di dimensione, timeout e validazione dei redirect. Nessun fetch diretto di URL arbitrari.
8. **Un solo deploy logico.** Compose avvia proxy, `web`, `api`, `db` (e worker se attivo) con health check; migrazioni, `collectstatic` e bootstrap sono passi del container `api`, non del frontend. Le due immagini possono essere aggiornate separatamente solo se il contratto API resta compatibile.
9. **Fallback se M0 mostra attrito eccessivo.** Se gli spike dimostrano che il doppio runtime rende le fondamenta fragili, la decisione si registra in un ADR entro M0 scegliendo una riduzione a un solo runtime (Next full-stack oppure Django + template/HTMX) invece di accumulare eccezioni a questi confini.

## 14. Provider dei dati

### 14.1 Decisione bloccante e separazione MVP-A / MVP-B

Nella discussione iniziale era stata proposta AniList. La documentazione ufficiale [AniList: Terms of Use](https://docs.anilist.co/guide/terms-of-use), consultata il 18/12/2026, contiene però restrizioni sull'uso della sua API in tracker concorrenti non complementari, sull'archiviazione tramite API e sulla raccolta massiva di dati. **Il progetto non deve assumere che l'uso personale o gratuito renda automaticamente consentita questa integrazione.**

Prima di usare AniList per un tracker indipendente, verificare l'applicabilità delle condizioni e ottenere chiarimenti o autorizzazione quando necessaria. Non aggirare le restrizioni usando scraping, mirror o proxy. Non importare massivamente catalogo, sinossi, immagini o punteggi senza diritti adeguati.

**Regola di progetto:** il gate provider è un'attività di **M0**, con esito registrato in un ADR entro la fine di M0. Fino al superamento del gate il prodotto avanza come **MVP-A** con catalogo manuale; nessun requisito P0 di MVP-A dipende dalla fonte esterna e nessuna UI presenta punteggi esterni mancanti come zero o inventati. Esiti ammessi del gate: (a) fonte approvata con condizioni documentate; (b) fonte non idonea, MVP-B sospeso; (c) sperimentazione limitata con feature flag spento in produzione. In assenza di una fonte autorizzata il gate resta aperto e MVP-B non può essere dichiarato concluso.

**Matrice dati per fonte (da compilare nel gate):** per ogni campo (titolo, titolo originale, sinonimi, sinossi, copertina, generi/tag, formato, date, episodi, durata, studio, punteggio esterno, conteggio voti, popolarità, ranking) indicare: utilizzabile in produzione sì/no, memorizzabile in DB sì/no/con limiti, TTL massimo, attribuzione richiesta, link alla fonte obbligatorio, note. L'adapter e i modelli devono rispettare la matrice: se un campo non è memorizzabile non entra nel DB; l'adapter restituisce `None` e la UI mostra "Non disponibile".

### 14.2 Candidati

| Fonte | Interesse | Verifiche necessarie |
|---|---|---|
| AniList | Ricchezza di generi, tag e ranking | Compatibilità tracker, autorizzazione, caching, dati e immagini |
| TMDB | Film e serie TV, immagini e voti; candidato non specialistico | Copertura anime, attribuzione, condizioni API e immagini, caching e filtri |
| Kitsu | API catalogo anime | Condizioni d'uso dati, copertura, affidabilità e granularità dei filtri |
| MyAnimeList — API ufficiale | Copertura anime, voti community e ranking | Verificare termini dell'API ufficiale, uso consentito, attribuzione, caching, immagini e quote; l'accesso gratuito non implica riuso illimitato dei dati |
| Jikan / servizi MAL non ufficiali | Possibile copertura anime | Jikan è un'interfaccia non ufficiale; l'accessibilità tecnica non implica permesso di riuso dei dati sottostanti; non usarlo al posto dell'API ufficiale per aggirarne i limiti |
| Catalogo proprio/manuale | Nessuna dipendenza tecnica; adatto a test e fallback | Inserire solo metadati e risorse utilizzabili legittimamente; non offre voti esterni di default |

TMDB è un candidato da valutare per uso personale non commerciale: la sua [FAQ API](https://developer.themoviedb.org/docs/faq) descrive accesso non commerciale con attribuzione; questo non sostituisce la verifica dei termini completi e delle condizioni per i singoli dati. Kitsu dispone di [documentazione API](https://hummingbird-me.github.io/api-docs/); la licenza del codice/documentazione non è di per sé una licenza sul catalogo o sulle copertine. Tutte le fonti vanno verificate sulla documentazione corrente, non su questo solo elenco.

### 14.3 Adapter

Contratto interno indicativo in Python (backend Django; il frontend non conosce i provider):

```python
from typing import Protocol

class AnimeProvider(Protocol):
    name: str
    capabilities: ProviderCapabilities  # flag: ricerca, generi, punteggi, conteggi, stagioni, ranking, immagini, permessi cache

    def search(self, query: SearchQuery) -> SearchPage: ...
    def get_anime(self, external_id: str) -> ProviderAnime: ...
    def get_ranking(self, filters: RankingFilters) -> RankingPage | None: ...  # None se non supportato
```

`ProviderCapabilities` specifica supporto ricerca, generi, punteggi, conteggi voti, stagioni, ranking globale, immagini e permessi di memorizzazione. I DTO normalizzati (Pydantic o dataclass) contengono campi facoltativi per informazioni non disponibili e metadati di provenienza, aggiornamento e scala del rating. Esiste un adapter `ManualCatalogProvider` per il catalogo locale e un `FakeProvider` deterministico per i test; nessuna chiamata di rete nei test.

### 14.4 Integrazione e caching

- Leggere le policy applicabili prima di determinare dati persistibili, TTL, attribution e immagini.
- Nessuna sincronizzazione dell'intero catalogo per default; richieste on-demand per ricerca, dettagli e ranking autorizzati.
- Persistenza delle informazioni proprie dell'utente, degli ID esterni e dei metadati solo nella misura consentita dal provider.
- Chiamate HTTP solo dal backend Django/worker (httpx); il browser non parla mai con la fonte esterna.
- Richieste con timeout, limite di concorrenza, backoff con jitter su errori temporanei e rispetto dei limiti dichiarati, incluso Retry-After quando disponibile.
- Evitare retry su errori di autenticazione o richieste invalide.
- Se la policy consente cache: chiavi contenenti provider/query, scadenze configurabili; conservare solo campi ammessi. Se un dato scade, gestirne aggiornamento o rimozione secondo la policy.
- Copertine: nessun fetch diretto di URL arbitrari da `next/image`; usare proxy immagini del backend (o host del proxy) con allowlist di host, blocco IP privati/loopback/link-local, controllo di redirect, `Content-Type`, limiti di dimensione e timeout; rispettare attribuzione e condizioni su hotlink.
- Provider indisponibile: mantenere liste e voti personali, mostrare campi esterni mancanti o obsoleti solo se legittimamente disponibili.
- Non fondere schede di fonti diverse per solo titolo: usare mapping curati e identificatori stabili; preferire controllo umano nei casi ambigui.
- Test con adapter fittizio e fixture create per il progetto, non con interi dump non autorizzati.

### 14.5 Gate di accettazione provider (bloccante per MVP-B)

Per essere attivato in produzione, il provider deve superare un gate documentato in un ADR contenente: termini e data di consultazione; base d'uso dichiarata senza pretese di consulenza legale; attribuzione; diritti su immagini e metadati; matrice dati di §14.1; copertura reale di ricerca, ranking e filtri per genere/anno/stato; regole di cache e TTL; quote e limiti; gestione errori e revoca accesso; piano di uscita (export dati utente indipendente dal provider). Esiti ammessi: approvato, approvato con restrizioni, non idoneo. Se non c'è una fonte idonea, lasciare il provider esterno disabilitato con feature flag; non simulare la community reale. Il gate avvia in parallelo M1–M5 di MVP-A e non le blocca.

## 15. Modello dati

Schema concettuale PostgreSQL gestito tramite Django ORM e migrazioni Django, con nomi indicativi in inglese. Il modello utente personalizzato (`users`) è definito prima della prima migrazione. PK = chiave primaria; FK = chiave esterna; UQ = univoco; CHECK = vincolo di controllo. I timestamp tecnici usano timestamptz/UTC; date personali prive di orario usano DATE.

### 15.1 Entità principali — MVP

| Tabella | Campi essenziali | Vincoli e note |
|---|---|---|
| users | id PK, username, email, display_name, avatar_url, role, status, locale, timezone, created_at, updated_at | Modello utente custom; username normalizzato UQ; email normalizzata UQ se usata per login/recupero; timezone IANA |
| auth_accounts / sessions | Tabelle gestite da Django auth/django-allauth + django-axes | Sessioni su database revocabili; segreti TOTP, codici di recupero e token protetti/hashati; revoca immediata su sospensione, logout, cambio password/ruolo |
| privacy_settings | user_id PK/FK, profile_visibility, ratings_visibility, list_visibility, watchlist_visibility, stats_visibility, reviews_visibility, rankings_visibility, contribute_to_community | Default PRIVATE e contributo false |
| anime | id PK, title_display, title_original?, synopsis?, cover_url?, format?, release_status?, start_date?, end_date?, episode_count?, duration_minutes?, adult_content?, created_at, updated_at | Identità interna; metadati persistiti solo se autorizzati, campi opzionali |
| anime_titles | id PK, anime_id FK, kind (DISPLAY/ORIGINAL/ENGLISH/ROMANIZED/SYNONYM), locale?, title, normalized_title | UQ(anime_id, kind, normalized_title); indice trigram/GIN su normalized_title; usato per ricerca e tie-break; popolato solo con titoli lecitamente persistibili |
| anime_external_refs | id PK, anime_id FK, provider, external_id, source_url?, fetched_at?, expires_at? | UQ(provider, external_id); mapping multiplo ammesso; nessun merge automatico per solo titolo |
| external_ratings | id PK, anime_external_ref_id FK, raw_score?, raw_scale_min?, raw_scale_max?, normalized_score?, vote_count?, popularity?, fetched_at, expires_at? | UQ(anime_external_ref_id); CHECK scala valida e normalized_score 0..10 quando presente; dati mancanti null, mai 0 |
| genres | id PK, slug, display_name | UQ(slug); display_name traducibile in UI mantenendo slug stabile |
| anime_genres | anime_id FK, genre_id FK | PK composta; associazione solo dove autorizzata |
| user_anime | id PK, user_id FK, anime_id FK, status, progress, score_tenths?, favorite, priority, started_on?, completed_on?, private_note?, version, created_at, updated_at | UQ(user_id, anime_id); CHECK score_tenths NULL o 10..100, progress >= 0, version >= 0 |
| user_activity | id PK, user_id FK, anime_id FK opzionale, event_type, payload_minimal, created_at | Eventi minimi per statistiche; niente segreti; retention e pulizia documentate |
| app_settings | id PK, registration_mode, provider_name, feature_flags, updated_at, updated_by FK | Singleton o config tipizzata; modifiche solo via service con audit |
| audit_logs | id PK, actor_user_id?, action, target_type, target_id?, outcome, request_id?, created_at | Append-only; traccia azioni privilegiate, senza segreti o note personali; retention definita |
| idempotency_keys | user_id FK, action_key, request_hash, response_status?, response_metadata, expires_at | UQ(user_id, action_key); scadenza e cleanup schedulato; stessa chiave con payload diverso → 409 |

Il campo anime.title_display rappresenta il titolo lecitamente persistibile necessario al tracker, ad esempio inserito dall'admin o disponibile da un provider autorizzato al salvataggio. I titoli alternativi e i sinonimi ricercabili vivono in `anime_titles` (popolati dal catalogo manuale o da provider solo se la matrice dati li consente). Se i termini non permettono di salvare certi campi, recuperarli soltanto quando consentito e non metterli nel DB; il fallback manuale dev'essere indipendente.

Anime personali aggiunti manualmente: mantenere un catalogo di record manuali creati e curati dall'admin nella prima versione. Gli utenti ordinari, in futuro, possono proporre aggiunte senza modificare direttamente il catalogo comune. Un eventuale catalogo manuale privato richiede un campo owner e controlli dedicati.

### 15.2 Entità aggiuntive — P1

| Tabella | Campi essenziali | Vincoli e note |
|---|---|---|
| rating_criteria | id, key, label, active | UQ(key); criterio di sistema |
| user_anime_ratings | user_anime_id FK, criterion_id FK, score_tenths | PK composta; CHECK score 10..100 |
| personal_tags | id, user_id FK, name, normalized_name, color?, spoiler | UQ(user_id, normalized_name) |
| user_anime_tags | user_anime_id FK, personal_tag_id FK | PK composta; appartenenza allo stesso owner obbligatoria |
| reviews | id, user_anime_id FK, body, spoiler, visibility, created_at, updated_at | UQ(user_anime_id) se una recensione per anime |
| collections | id, user_id FK, name, description?, kind, filter_config?, visibility, version, timestamps | kind = DYNAMIC o MANUAL; schema filtri validato e versionato; CHECK version >= 0 |
| collection_items | collection_id FK, anime_id FK, position | UQ(collection_id, anime_id), UQ(collection_id, position); CHECK position >= 0 |
| import_jobs | id, user_id FK, status, mapping_config, counts, errors?, created_at | Preview/commit distinti; retention file temporanei |
| watch_cycles | id, user_anime_id FK, cycle_number, progress, started_on?, completed_on? | Rewatch opzionale; UQ(user_anime_id, cycle_number); CHECK progress >= 0 e cycle_number >= 1 |

Se si aggiungono watch_cycles, migrare il progresso iniziale nel primo ciclo senza perdere storia, e ridefinire esplicitamente le metriche sugli episodi complessivi. Tutti i campi `score_tenths` e `progress` delle tabelle P1 seguono gli stessi CHECK e la stessa conversione `Decimal` dell'MVP.

### 15.3 Entità aggiuntive — P2/P3

| Tabella | Campi essenziali | Vincoli e note |
|---|---|---|
| invites | id, created_by FK, token_hash, email_binding?, expires_at, redeemed_by?, redeemed_at?, revoked_at? | Hash del token, consumo atomico, massimo utilizzo 1 |
| friendships | id, user_low FK, user_high FK, requested_by FK, status, timestamps | Coppia canonica UQ; user_low ≠ user_high; requested_by nella coppia |
| user_blocks | blocker_id FK, blocked_id FK, created_at | PK composta, no self-block |
| community_rating_summary | anime_id PK/FK, eligible_count, sum_score_tenths, calculated_at | Ricalcolabile dai voti eleggibili; non materializzare statistiche non autorizzate verso utenti |
| content_reports | id, reporter_id FK, target_type, target_id, reason, status, moderator_id?, timestamps | P2, moderazione contenuti pubblici |
| recommendations | id, from_user_id FK, to_user_id FK, anime_id FK, text?, created_at, read_at? | P3, verifica amicizia e blocchi |
| collection_members | collection_id FK, user_id FK, role, created_at | P3, UQ(coppia); permessi editor/reader |

La tabella community_rating_summary è opzionale: iniziare dal calcolo diretto con query autorizzate; se cresce l'uso, introdurre materializzazione/invalidazione coerente. L'aggregato non va mai considerato una fonte di autorizzazione.

### 15.4 Relazioni

```mermaid
erDiagram
    USERS ||--|| PRIVACY_SETTINGS : configures
    USERS ||--o{ USER_ANIME : owns
    ANIME ||--o{ USER_ANIME : tracked_by
    ANIME ||--o{ ANIME_TITLES : has_names
    ANIME ||--o{ ANIME_EXTERNAL_REFS : identifies
    ANIME_EXTERNAL_REFS ||--o| EXTERNAL_RATINGS : scores
    ANIME ||--o{ ANIME_GENRES : classified
    GENRES ||--o{ ANIME_GENRES : labels
    USERS ||--o{ PERSONAL_TAGS : creates
    USER_ANIME ||--o{ USER_ANIME_TAGS : tagged
    PERSONAL_TAGS ||--o{ USER_ANIME_TAGS : applies
    USER_ANIME ||--o{ USER_ANIME_RATINGS : evaluated
    RATING_CRITERIA ||--o{ USER_ANIME_RATINGS : defines
    USER_ANIME ||--o| REVIEWS : reviewed
    USERS ||--o{ COLLECTIONS : owns
    COLLECTIONS ||--o{ COLLECTION_ITEMS : contains
    ANIME ||--o{ COLLECTION_ITEMS : referenced
    USERS ||--o{ FRIENDSHIPS : participates
    USERS ||--o{ INVITES : creates
```

### 15.5 Indici, vincoli e integrità

**Indici e ricerca**

- `user_anime(user_id, status, updated_at)`, `user_anime(user_id, score_tenths DESC)`, `user_anime(anime_id, score_tenths)` per tracciamento e aggregati autorizzati.
- `anime_titles` con indice GIN trigram su `normalized_title` (`gin_trgm_ops`) e indice full-text multilingua solo se le query reali lo richiedono; UQ(anime_id, kind, normalized_title).
- `anime_genres(genre_id, anime_id)`, `anime_external_refs(provider, external_id)` unico, `anime(format, start_date)` se le query lo richiedono.
- `user_activity(user_id, created_at)`, `idempotency_keys(expires_at)` per cleanup, `audit_logs(created_at)` e `audit_logs(actor_user_id, created_at)`, `friendships(user_low, status)` e `friendships(user_high, status)`.
- Gli indici di ordinamento devono coprire anche il tie-break (es. `(user_id, score_tenths DESC, normalized_title, anime_id)` dove misurato utile) e vanno verificati con `EXPLAIN` su dati di prova realistici; nessuna ottimizzazione preventiva non misurata.

**Normalizzazione titoli e collation**

Una sola funzione backend (condivisa da ricerca, salvataggio e tie-break) applica: normalizzazione Unicode NFC, trim, case folding, rimozione di punteggiatura/diacritici secondo regola documentata, compressione degli spazi. Il tie-break alfabetico usa `normalized_title` con collation deterministica (ordine binario/C), così l'ordine è identico tra ambienti e non dipende dalla locale del server. Test con titoli giapponesi, romanizzati, accenti, simboli e emoji.

**Vincoli e invarianti**

- CHECK: `user_anime.score_tenths IS NULL OR BETWEEN 10 AND 100`, `progress >= 0`, `version >= 0`; analoghi per tabelle P1/P2; scala esterna valida e `normalized_score` tra 0 e 10 quando non null; `friendships.user_low < user_high`; `user_blocks` senza self-block.
- Unique: `UQ(user_id, anime_id)`, `UQ(provider, external_id)`, `UQ(collection_id, anime_id)`, `UQ(collection_id, position)` (differibile o aggiornamento in due fasi nella stessa transazione), coppia canonica unica per `friendships`.
- Regole cross-table (stesso owner di tag e lista, `progress <= episode_count` quando il totale è noto, `requested_by` nella coppia, ultimo Super Admin attivo) applicate in service transaction con lock e test dedicati; FK composte dove adatte. Non affidarsi ai form o all'admin.
- Preferire ID generati lato server (UUIDv7/ULID oppure bigint: scelta in ADR M0). Esporre solo ID interni necessari; nessun ID sequenziale come unica difesa contro enumerazione.

**Transazioni e concorrenza**

- **+1 episodio:** in un'unica transazione si inserisce la chiave di idempotenza `(user_id, action_key)` unica; se esiste già, si verifica `request_hash` e si restituisce la risposta memorizzata (stessa chiave con corpo diverso → 409). Altrimenti si blocca la riga `user_anime` con `select_for_update`, si valida, si incrementa, si aggiorna `version`, si registra `user_activity`, si salva la risposta e si esegue commit. Richieste parallele con chiavi diverse si serializzano sulla riga e contano entrambe; il retry della stessa chiave non duplica. Test T07 con thread/processi reali e PostgreSQL, non con mock.
- **Conflitto di versione:** `PUT/PATCH` inviano la `version` letta; l'aggiornamento è condizionale (`WHERE id = ... AND version = ...`) o sotto lock; zero righe aggiornate → 409 `VERSION_CONFLICT` con `currentVersion`, nessuna modifica parziale.
- **Operazioni sensibili:** bootstrap, retrocessione/eliminazione dell'ultimo Super Admin, accettazione e consumo inviti, riordino liste, sospensione utenti usano transazioni con lock; nessun pattern read-then-write fuori transazione.
- Isolamento di default `READ COMMITTED` con lock espliciti; eventuali eccezioni documentate. Test di concorrenza in `backend/tests/concurrency/` eseguiti in CI.

**Pulizia, retention e cancellazione**

- Management command schedulati (cron/worker): eliminazione di `idempotency_keys` scadute; rimozione della cache provider scaduta secondo TTL; pulizia/aggregazione di `user_activity` oltre la retention configurabile (default documentato) mantenendo le statistiche derivabili.
- Cancellazione account: transazione unica che revoca le sessioni, rimuove i contributi aggregati, elimina o anonimizza i dati personali correlati (`user_anime`, note, recensioni, collezioni, tag, preferenze) preservando il catalogo condiviso e senza riferimenti orfani; `audit_logs` conserva solo il minimo necessario. Non cancellare l'ultimo Super Admin senza procedura di successione documentata. I backup seguono la retention dichiarata: non promettere cancellazione immediata da snapshot immutabili.
- Audit append-only: permessi applicativi solo inserimento/lettura, nessuna modifica o cancellazione da admin/ORM; eventuale trigger DB o ruolo DB dedicato a protezione; retention definita.
- Export e risposte contengono solo dati propri e mai segreti, token o dati altrui.

## 16. API interne e contratti

API JSON canonica sotto `/api/v1`, implementata con **Django Ninja**, documentata da uno schema **OpenAPI** generato e versionato. È l'unica superficie di mutazione del dominio: il frontend Next.js la consuma tramite il client TypeScript generato (§13.5); nessuna server action o route handler di Next contiene logica di dominio, accesso al DB o autorizzazione. I Server Components di Next possono leggere tramite URL interno inoltrando il cookie dell'utente. I percorsi sono indicativi e non indicano implementazione già esistente.

| Metodo e percorso | Funzione | Accesso |
|---|---|---|
| GET /auth/csrf | Assicura/restituisce il cookie CSRF per il client | Pubblico |
| POST /auth/login | Login (credenziali e flow MFA secondo libreria scelta), imposta cookie sessione e CSRF; rate limited | Pubblico |
| POST /auth/logout | Revoca la sessione corrente lato server | Login |
| POST /auth/password/reset/request | Avvia recupero con risposta neutra; rate limited | Pubblico |
| POST /auth/password/reset/confirm | Conferma reset con token monouso e revoca tutte le sessioni | Pubblico |
| GET /me | Profilo dell'utente corrente | Login |
| PATCH /me | Aggiorna profilo proprio | Login |
| GET /me/privacy | Leggi impostazioni proprie | Login |
| PATCH /me/privacy | Aggiorna privacy e contributo aggregato | Login, P2 |
| GET /anime/search?q=... | Ricerca paginata | Login |
| GET /anime/:id | Scheda normalizzata e dati visibili | Login |
| GET /library | Lista propria, filtri e paginazione | Login |
| PUT /library/:animeId | Crea/aggiorna record personale | Login, owner derivato dalla sessione |
| PATCH /library/:animeId | Aggiorna stato, voto, note, progresso | Login, owner |
| POST /library/:animeId/progress | Incremento atomico (Idempotency-Key) | Login, owner |
| DELETE /library/:animeId | Rimuovi dalla lista | Login, owner |
| GET /rankings?source=... | Ranking autorizzato, filtri | Login |
| GET /stats/me | Statistiche proprie | Login |
| GET /me/export | Export JSON completo dei propri dati (CSV in P1) | Login, owner |
| POST /imports/preview | Anteprima import file | Login, P1 |
| POST /imports/:id/commit | Applica import confermato | Login, owner, P1 |
| GET/POST /collections | Liste dinamiche/manuali | Login, P1 |
| PATCH/DELETE /collections/:id | Modifica o elimina | Owner, P1 |
| PUT /collections/:id/order | Riordina in transazione e versione | Owner, P1 |
| GET /users/:username | Profilo e informazioni autorizzate | Login, P2 |
| GET/POST /friends/requests | Richieste personali | Login, P2 |
| POST /friends/requests/:id/accept | Accetta richiesta ricevuta | Destinatario, P2 |
| DELETE /friends/:id | Rimuove amicizia/richiesta propria | Partecipante, P2 |
| POST /blocks | Blocca utente | Login, P2 |
| POST /invites/redeem | Consuma invito | Modalità inviti, P2 |
| GET /admin/users | Elenco utenti amministrabile | Admin/Super Admin |
| PATCH /admin/users/:id/status | Sospendi/riattiva, con controlli gerarchia | Admin/Super Admin |
| PATCH /admin/users/:id/role | Modifica ruolo | Super Admin |
| GET/PATCH /admin/settings | Configurazione di sistema | Super Admin |
| GET /admin/audit | Consultazione audit | Super Admin; admin solo se filtrato |
| POST /admin/invites | Crea invito | Ruolo abilitato, P2 |

Se si adotta `django-allauth` headless, i percorsi di login, reset e MFA possono essere quelli esposti dalla libreria, montati sotto `/api/v1/auth/` e documentati nello stesso schema OpenAPI: il contratto resta unico. Gli endpoint `/api/v1/admin/*` sono **P1** e servono solo se in futuro si creerà una UI admin dedicata; in P0 l'amministrazione passa da Django Admin (§12.1).

### 16.1 Esempio ranking

Richiesta:

```text
GET /api/v1/rankings?source=personal&genres=romance,comedy&genreMode=all&status=COMPLETED&yearFrom=2020&limit=20
```

Risposta illustrativa:

```json
{
  "source": "personal",
  "scope": "my-rated-anime",
  "scoreScale": { "min": 1, "max": 10 },
  "updatedAt": "2026-12-18T12:00:00Z",
  "items": [
    {
      "animeId": "demo-01",
      "rank": 1,
      "title": "Titolo dimostrativo",
      "personalScore": 9.5,
      "externalScore": null,
      "externalProvider": null,
      "eligibleVoteCount": null
    }
  ],
  "total": 1,
  "nextCursor": null
}
```

Definire enumerazioni, filtri ammissibili, casi di incompatibilità (es. source=manual senza collectionId), limite massimo pagina (default 20, massimo 50) e **cursore keyset opaco** (base64url di `{sort, key, id, filtersHash}`) validato dal server contro ordinamento e filtri correnti: cursore manomesso o incompatibile → 400 `INVALID_CURSOR`, niente offset profondi. Il cursore include sempre la chiave di ordinamento, il tie-break e l'ID per un ordine stabile tra pagine. Se la fonte non supporta ricerche globali con quei filtri, dichiarare ambito e limitazioni; non usare un sottoinsieme per eguagliare l'intero ranking.

### 16.2 Esempio tracking

```json
{
  "status": "WATCHING",
  "progress": 7,
  "score": 8.5,
  "favorite": true,
  "version": 4
}
```

Il backend:
- Ricava user_id dalla sessione, mai dal JSON del client.
- Verifica sessione, CSRF, esistenza dell'anime e regole di progresso.
- Converte lo score con `Decimal` nel formato interno in decimi, rifiutando precisione o scala non valide.
- Verifica la versione, aggiorna atomicamente e restituisce il record normalizzato; in caso di versione obsoleta risponde 409 `VERSION_CONFLICT` con `currentVersion`.
- Rifiuta campi non consentiti (schema Pydantic con campi extra vietati), ad esempio role o userId.

Errori: 400 input invalido, 401 non autenticato, 403 non autorizzato o CSRF mancante, 404 per risorsa privata da non rivelare, 409 conflitto/versione obsoleta, 429 limiti, 502/503 provider indisponibile. Restituire codice stabile, messaggio utile e requestId, senza stack trace e dati interni.

### 16.3 Contratto comune, errori e concorrenza

- **Formato:** JSON UTF-8; date ISO 8601 (`YYYY-MM-DD` per campi DATE, RFC 3339 UTC per timestamp); ID stringa opachi; `null` distinto da 0 e da "non valutato"; campi sconosciuti rifiutati negli input (schema Pydantic `extra="forbid"`); limiti su dimensione corpo, query e paginazione.
- **Sessione e CSRF:** tutte le richieste mutanti richiedono cookie di sessione valido, `X-CSRFToken` uguale al cookie CSRF e `Origin`/`Referer` coerenti; in mancanza → 403 `CSRF_FAILED` senza effetti collaterali. Le risposte personali non sono cacheabili (`Cache-Control: private, no-store`). CORS disabilitato in produzione. Upload/import (P1): `multipart/form-data` con limite di dimensione, tipo atteso e nome file sanificato.
- **Errori:** envelope unico con codice stabile, messaggio leggibile, `requestId` e eventuali dettagli non sensibili; nessuno stack trace, query SQL, nome tabella o dettaglio di risorsa privata. Codici: `VALIDATION_ERROR` 400, `UNAUTHENTICATED` 401, `CSRF_FAILED` / `FORBIDDEN` 403, `NOT_FOUND` 404 (anche per risorse private altrui), `CONFLICT` / `VERSION_CONFLICT` 409, `RATE_LIMITED` 429 con `Retry-After`, `PROVIDER_UNAVAILABLE` 502/503, `INTERNAL_ERROR` 500. Esempio:

```json
{
  "error": {
    "code": "VERSION_CONFLICT",
    "message": "Il titolo è stato aggiornato in un'altra scheda.",
    "requestId": "req_7f3c...",
    "details": { "currentVersion": 5 }
  }
}
```

- **Concorrenza e idempotenza:** `version` obbligatoria su PATCH/PUT delle risorse versionate; 409 con `currentVersion` in caso di versione obsoleta; `POST /library/:animeId/progress` richiede `Idempotency-Key` (UUID generato dal client per azione) e restituisce la stessa risposta al retry; stessa chiave con payload diverso → 409 `IDEMPOTENCY_KEY_REUSED`. Retention delle chiavi configurabile, minimo 24 ore.
- **OpenAPI e client:** schema generato da Django Ninja in CI e committato in `backend/openapi.yaml`; client TS generato in `frontend/src/lib/api/generated`; il drift check fallisce se schema o client non sono aggiornati. `GET /api/v1/health/live` e `/health/ready` con risposte minime; health del frontend su `/healthz` gestito da Next separatamente.
- **Admin API:** `/api/v1/admin/*` sono P1 e non necessari in P0; se introdotti seguono lo stesso envelope, autorizzazione per ruolo e audit. In P0 l'amministrazione usa Django Admin.

## 17. Sicurezza, affidabilità e privacy tecnica

### 17.1 Checklist di sicurezza

- [ ] Autenticazione e sessioni gestite esclusivamente da Django (`django-allauth` headless oppure endpoint Ninja su auth nativa; decisione in ADR M0), con test end-to-end dal frontend Next.
- [ ] Password locali con hashing Django (Argon2 preferito, libreria mantenuta), policy ragionevole, nessuna password in chiaro, nessuna crittografia artigianale; eventuale OIDC opzionale via allauth.
- [ ] Cookie di sessione DB `Secure`, `HttpOnly`, `SameSite=Lax`, prefisso `__Host-` in produzione; cookie CSRF non HttpOnly; scadenza e rotazione configurate; nessun token in localStorage/sessionStorage.
- [ ] CSRF nativo Django attivo su tutte le mutazioni (`X-CSRFToken`), `CSRF_TRUSTED_ORIGINS` limitato a `APP_BASE_URL`, nessun CORS aperto; test T26.
- [ ] Reset password, inviti e verifica email con token monouso hashati, scadenza, rate limiting (`django-axes` + throttle Ninja con contatori su PostgreSQL) e risposte neutre anti-enumerazione.
- [ ] MFA TOTP obbligatoria per il Super Admin in produzione (allauth MFA/django-otp), codici di recupero hashati; consigliata per Admin; rivalutare i requisiti in caso di apertura pubblica.
- [ ] Autorizzazione default deny in Django, role check e object-level access control; nessun controllo di ruolo fatto solo in Next è considerato sufficiente.
- [ ] Sessioni revocate immediatamente su logout, sospensione, disattivazione, reset password e cambio ruolo; il vecchio cookie riceve 401; test T27 e verifica che la riattivazione non riattivi le sessioni precedenti.
- [ ] Ultimo Super Admin attivo protetto anche su richieste concorrenti (lock transazionale); Admin non può toccare Super Admin né modificare ruoli; tentativi di escalation registrati in audit.
- [ ] Schema Pydantic/Django Ninja con campi extra vietati; ORM Django parametrizzato (eventuali raw SQL solo con parametri); limiti su payload, file, query e paginazione; `manage.py check --deploy` pulito in produzione.
- [ ] Django Admin: modelli personali non registrati o redatti, permessi per gruppo, audit append-only, accesso admin con MFA; nessun segreto in chiaro; test che Admin e Super Admin non leggano voti/note privati dal pannello ordinario.
- [ ] XSS: rendering sicuro del testo utente (nessun HTML non fidato), test dedicati; CSP con nonce in Next; header di sicurezza coerenti (HSTS, `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy`) applicati da proxy, Django e Next.
- [ ] SSRF e immagini: proxy/allowlist per copertine esterne, blocco IP privati/loopback/link-local, controllo redirect, `Content-Type`, dimensione e timeout; `next/image` con `remotePatterns` limitati al proxy dell'app; nessun fetch server-side di URL arbitrari forniti dall'utente.
- [ ] Segreti solo lato server (container `api`/worker): `DJANGO_SECRET_KEY`, `DATABASE_URL`, `CATALOG_API_KEY`, credenziali SMTP/provider; nessuna variabile sensibile in `NEXT_PUBLIC_*`; ambienti distinti; log strutturati con redazione di cookie, token, password e header sensibili.
- [ ] Dipendenze e immagini: lockfile Python e Node, `pip-audit`/`npm audit`, scan immagine (Trivy o equivalente), aggiornamenti periodici; nessuna vulnerabilità critica nota non gestita prima del deploy.
- [ ] Backup: cifratura con chiave separata, copia off-site, prova di restore periodica registrata; restore mai da endpoint web.
- [ ] Avvio: nessuna credenziale predefinita, bootstrap solo da CLI, registrazione privata di default, inviti validati server-side e consumati atomicamente quando P2.

### 17.2 Principi privacy tecnica

- Le risorse appartengono all'account, non al browser o a un ID fornito dal client.
- Evitare telemetria di terze parti nell'MVP; logging minimo per salute e sicurezza.
- Esportazione self-service e procedura di cancellazione account; rimuovere i dati anche dagli aggregati e dai contenuti condivisi dove applicabile.
- Dati personali assenti dalle risposte delle pagine pubbliche e dai dati serializzati non necessari al client. I test di isolamento controllano anche HTML renderizzato e payload RSC/JSON delle pagine Next, non solo gli endpoint API.
- Nessun dato personale (liste, voti, note, statistiche) inviato ai provider esterni: le chiamate provider partono solo dal backend Django per metadati e ranking, mai per conto dell'utente.
- Non cache condivisa per voti personali, profili privati, note o amicizie; fetch SSR di Next con `no-store` per dati privati e nessuna cache CDN su pagine autenticate.
- Definire un'informativa e retention comprensibili prima di invitare utenti esterni. Per apertura pubblica, riesaminare obblighi privacy, gestione richieste utenti e policy di moderazione con competenza adeguata; il documento non certifica conformità normativa.

### 17.3 Qualità del servizio (target iniziali, da misurare)

- Funzioni locali (liste, voti, ranking del proprio catalogo): obiettivo risposta API Django p95 < 500 ms in condizioni normali, senza dipendenze esterne. Il rendering di pagina Next è misurato separatamente (tempo percepito), aggregando le letture nei Server Components ed evitando waterfall di fetch.
- Ricerca: mostrare feedback di caricamento subito; obiettivo < 2 s se il provider risponde normalmente; con catalogo manuale locale la ricerca resta rapida e indicizzata.
- UI utilizzabile a 360 px di larghezza senza overflow importante.
- Concorrenza iniziale: circa 1–20 utenti attivi con worker Gunicorn/Uvicorn e Next configurati di conseguenza, da verificare su hardware reale; il doppio runtime va misurato, non assunto gratuito.
- In caso di timeout esterno, restano utilizzabili almeno tracker e dati personali già presenti; l'API risponde con `PROVIDER_UNAVAILABLE` o campi obsoleti dichiarati, senza bloccare le funzioni locali.
- Nessun requisito di alta disponibilità/failover automatico per MVP privato.
- Stato health separato: `/api/v1/health/live` e `/health/ready` su Django (risposte minime), `/healthz` su Next; metriche essenziali e log strutturati con rotazione e requestId correlabile tra proxy, Next e Django.
- Le soglie sono obiettivi proposti, non prestazioni misurate.

## 18. Deployment, backup e manutenzione

### 18.1 Opzione consigliata

Self-hosting via Docker Compose su VPS, mini-PC o NAS compatibile; alternativa cloud gestita se si preferisce ridurre l'amministrazione manuale. Un VPS pubblico richiede hardening e aggiornamenti; per accesso esclusivamente personale è possibile usare una VPN privata invece di esporre il servizio direttamente a Internet.

```text
Browser
  -> HTTPS / VPN
     -> Reverse proxy (Caddy, Nginx o equivalente) - unico servizio esposto
        -> "/" e pagine UI             -> web: Next.js
        -> /api/v1, /admin/, /static/  -> api: Django (Gunicorn/Uvicorn)
             -> PostgreSQL (rete interna)
             -> provider esterno autorizzato, solo se configurato
        web: Next.js -> API Django via rete interna (INTERNAL_API_URL), cookie utente inoltrato
```

Container proposti:

- `proxy`: TLS, routing per percorso, header di sicurezza, unico esposto pubblicamente.
- `web`: Next.js (build standalone, utente non root).
- `api`: Django con worker Gunicorn/Uvicorn; esegue `migrate`, `collectstatic` e comandi una tantum (bootstrap, cleanup) come processi separati.
- `db`: PostgreSQL su rete interna, senza porta pubblicata; volume persistente.
- `worker`/scheduler e job di backup: opzionali, aggiunti quando cleanup, aggiornamenti provider o dump richiedono esecuzione schedulata.

Container `api`, `web` e `db` comunicano solo sulla rete interna; il database non pubblica porte su Internet. Segreti forniti tramite file env non committato o secret store dell'host, mai nell'immagine; backup e chiavi di cifratura fuori dai container. I file statici dell'admin Django sono serviti da Whitenoise o dal proxy da volume; nessun dato persistente nel filesystem effimero dei container. `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` e cookie `__Host-` sono coerenti con `APP_BASE_URL`; health check di `api` e `web` condizionano l'avvio del proxy.

### 18.2 Variabili d'ambiente (nomi interni indicativi)

```dotenv
# Container api / worker (Django) - mai esposte al browser
DJANGO_SETTINGS_MODULE=config.settings.prod
DJANGO_SECRET_KEY=
DJANGO_ALLOWED_HOSTS=
APP_BASE_URL=
DATABASE_URL=
CATALOG_PROVIDER=manual
CATALOG_API_KEY=
REGISTRATION_MODE=private
LOG_LEVEL=info

# Container web (Next.js)
INTERNAL_API_URL=http://api:8000
NEXT_PUBLIC_APP_BASE_URL=
```

Adattare i nomi alle versioni effettive di Django, Django Ninja e Next.js. Distribuire solo `.env.example` senza valori sensibili. Il bootstrap dell'admin usa il management command dedicato; non lasciare segreti di amministrazione persistenti dove non necessari. `DJANGO_SECRET_KEY`, `CATALOG_API_KEY`, `DATABASE_URL` e credenziali SMTP/provider non devono mai comparire in variabili `NEXT_PUBLIC_*` né nel bundle frontend.

### 18.3 Pipeline rilascio

1. Installazione dipendenze da lockfile (`uv sync --frozen`, `pnpm install --frozen-lockfile` o equivalenti) e build delle immagini `api` e `web`.
2. Controlli: Ruff/format, `manage.py check --deploy`, `makemigrations --check --dry-run`, pytest (unit, integration, concurrency) su PostgreSQL reale (Testcontainers o servizio CI), generazione OpenAPI + drift check del client TypeScript, eslint + `tsc --noEmit`, Vitest per utilità UI se presenti, Playwright E2E e axe selettivi, `pip-audit`/`npm audit`, scan immagini (Trivy o equivalente).
3. Build Next standalone e `collectstatic`; smoke test su staging/database di test.
4. Backup prima di migrazioni importanti.
5. Migrazioni applicate da un unico processo una tantum (`api`: `manage.py migrate --noinput`), fail-fast. Per modifiche incompatibili usare strategia expand/contract (espansione, backfill, rilascio N+1 di pulizia) invece di cambio distruttivo in un solo deployment.
6. Avvio delle nuove immagini; attesa health check di `api` e `web`; avvio proxy.
7. Smoke test: login con CSRF e cookie, revoca sessione dopo logout/sospensione, lista, modifica voto, ranking, export, accesso Django Admin.
8. Rollback delle immagini solo se lo schema è compatibile; per migrazioni incompatibili usare procedura di recovery collaudata (ripristino backup verificato) o il rilascio correttivo previsto da expand/contract.

### 18.4 Backup proposti

- Dump consistente PostgreSQL giornaliero e prima di aggiornamenti/migrazioni (formato custom `pg_dump`), con checksum di integrità.
- Conservazione iniziale suggerita: 7 giornalieri e 4 settimanali, da adattare a capacità e privacy.
- Cifratura del dump prima che lasci il server; **chiave di cifratura gestita separatamente dal backup** (secret manager o custodia dell'operatore), mai nello stesso bucket, nello stesso repository o nella stessa immagine del backup. Copia off-site protetta con permessi minimi e accesso solo agli operatori necessari.
- `api` e pannello admin mostrano solo data/ora ed esito dell'ultimo backup e dell'ultima prova di restore, senza contenuto.
- Procedura di restore documentata e provata: almeno **trimestrale e prima di ogni rilascio maggiore**, su database isolato, con script `restore-check` che verifica numero utenti, liste, voti, integrità FK, vincoli e un export campione; esito, data e durata registrati. Un restore mai provato non è considerato un backup valido.
- Backup dei dati propri distinto dalla cache provider; rispettare le condizioni di conservazione dei dati esterni.
- Definire selettività, retention e rimozione dei dati da backup nel ciclo di conservazione; non promettere cancellazione immediata da snapshot immutabili.
- Obiettivo RPO (perdita massima di dati) 24 h e RTO (tempo di recupero) 2–4 h, da verificare con prova pratica; non garantiti finché non misurati.

Dimensionamento iniziale orientativo: 2 vCPU e 4 GB RAM come punto di partenza per pochi utenti; verificare l'uso reale di PostgreSQL, Django, Next e proxy. Le build Next.js e le migrazioni possono richiedere più RAM del runtime e vanno eseguite in CI o fuori dall'host di produzione se questo è limitato. Non è un preventivo né una garanzia di prestazioni: costi di hosting, dominio, backup remoto e eventuale licenza provider dipendono dalle scelte effettive.

## 19. Importazione ed esportazione

### 19.1 Export JSON (P0) e CSV (P1)

**P0:** export JSON versionato come formato completo, generato e scaricato dal backend Django (`GET /api/v1/me/export`) dietro sessione autenticata. Includere ID interni ed eventuali riferimenti esterni consentiti, dati propri di tracking, voto, stato, date, progressi, preferiti, note, tag e ranking quando disponibili. Non includere credenziali, token, dati altrui o catalogo esterno non esportabile. L'export è un'istantanea coerente dei dati dell'utente e non un backup del server.

Esempio JSON proprio:

```json
{
  "schemaVersion": 1,
  "exportedAt": "2026-12-18T12:00:00Z",
  "entries": [
    {
      "animeRef": { "internalId": "demo-01" },
      "title": "Titolo inserito manualmente",
      "status": "COMPLETED",
      "progress": 12,
      "score": 9.5,
      "startedOn": "2026-10-01",
      "completedOn": "2026-10-12",
      "favorite": true,
      "privateNote": "Nota dimostrativa"
    }
  ]
}
```

**P1:** export CSV in UTF-8 come formato leggibile, con quoting corretto e neutralizzazione di formule spreadsheet in campi testuali non fidati. L'export, in entrambi i formati, non sostituisce il backup server, ma garantisce portabilità.

### 19.2 Import (P1)

Supportare il proprio JSON e CSV; valutare poi XML o altri formati di esportazione ufficiale di liste personali degli utenti. Nessuna raccolta automatica di liste private esterne senza autorizzazione. L'import richiede:

1. Upload limitato e validazione del formato (niente parser XML con entità esterne).
2. Parsing in area isolata, senza scritture definitive.
3. Match per ID esterno documentato, poi suggerimento per titolo/anno/formato; mai unione automatica nei casi ambigui.
4. Anteprima con conteggi: nuovi, duplicati, conflitti, non associati.
5. Strategia esplicita per conflitti: conserva locale (default), sovrascrivi, seleziona manualmente.
6. Normalizzazione dello score solo con scala origine conosciuta, mapping stati e date.
7. Commit confermato con transazione o batch idempotenti e resoconto di eventuali errori.
8. Cancellazione dei file temporanei; possibilità di esportare prima della modifica.

Testare reimport dello stesso file senza duplicare record. Non perdere note o voti locali senza scelta esplicita.

## 20. Roadmap e backlog

La sequenza è proposta, non una stima garantita. Per uno sviluppatore individuale, durata indicativa in giornate di lavoro effettivo, escluse attese autorizzazioni provider e iterazioni di design. Le stime hanno incertezza ampia: buffer consigliato **50–100%**, da ricalibrare dopo M1 con dati reali. Priorità assoluta: ottenere presto lo **walking skeleton** (flusso Esplora → Watchlist → Visione → Completato → Voto → Ranking Romance con catalogo manuale, attraverso UI Next e API Django) prima di completare admin e rifiniture.

| Milestone | Indicazione | Deliverable |
|---|---:|---|
| M0 — Fondamenta, decisioni e spike | 3–5 gg | ADR (architettura, auth/sessioni/CSRF, rate limiting, provider gate avviato), repo scaffold Django + Next + Caddy + PostgreSQL, schema MVP-A iniziale, wireframe desktop/mobile, due spike timeboxati: login con sessione/CSRF/revoca end-to-end; query ranking con cursore, tie-break e test `EXPLAIN` |
| M1 — Accesso e dati | 4–6 gg | Progetto Django, utente custom, migrazioni, `bootstrap_admin`, sessioni DB/CSRF/MFA, autorizzazioni, test di isolamento; prima pagina login Next collegata all'API |
| M2 — Catalogo | 3–6 gg | Adapter manuale + `FakeProvider`, ricerca su `anime_titles`/pg_trgm, dettaglio, catalogo manuale in Django Admin; fonte esterna solo in MVP-B dopo il gate |
| M3 — Tracker | 4–7 gg | Watchlist, stati, progresso atomico idempotente, voti, note, preferiti; schermate Next collegate tramite client generato |
| M4 — Ranking, dashboard e statistiche | 4–7 gg | Ranking personale con filtri AND/OR, spareggi, cursore; dashboard e statistiche base (timezone utente); ranking esterno solo in MVP-B |
| M5 — Admin, export e rilascio | 4–8 gg | Django Admin personalizzato (utenti, ruoli, catalogo, audit, salute), export JSON, Compose proxy+web+api+db, backup cifrato e restore provato, QA/E2E + axe, deploy privato |
| **MVP-A** | **22–39 gg indicativi; con buffer 50–100% ~33–78 gg** | P0 utilizzabile in privato con catalogo manuale e ranking personale, indipendente da fonti esterne |
| MVP-B — Esterno | Da stimare dopo il gate provider e MVP-A | Voto e ranking community esterna, voto esterno, ambito dichiarato, feature flag |
| M6 — Power user | Da stimare | Tag, criteri, ranking manuali, import, statistiche avanzate, export CSV |
| M7 — Closed beta amici | Da stimare | Inviti, amicizie, privacy e aggregati |
| M8 — Community estesa | Da stimare | Moderazione, condivisione, suggerimenti, eventuale pubblico |

### 20.1 Backlog P0 (MVP-A, primo rilascio)

| ID | As a user / admin | Esito verificabile |
|---|---|---|
| CORE-01 | Come sviluppatore voglio un avvio ripetibile | Compose proxy+web+api+db, `.env.example`, migrazioni Django, schema OpenAPI + client TS generato, README |
| AUTH-01 | Come proprietario voglio creare il mio account | `bootstrap_admin` produce un Super Admin senza credenziali predefinite |
| AUTH-02 | Voglio accedere in sicurezza | Login/logout Django con sessione DB e CSRF, route protette, pagine Next collegate |
| AUTH-03 | Voglio predisporre più utenti | Ogni query delle liste filtra per owner; test con due account e payload SSR/RSC |
| AUTH-04 | Voglio sessioni revocabili e mutazioni protette | Sospensione/logout → 401 alla richiesta successiva; mutazione senza CSRF → 403; MFA TOTP Super Admin attiva in produzione |
| CAT-01 | Voglio cercare gli anime | Risultati paginati e indicizzati dal catalogo manuale locale |
| CAT-02 | Voglio aprire una scheda | Informazioni disponibili e azioni personali funzionanti |
| LIB-01 | Voglio creare la watchlist | Aggiunta senza duplicati, stato PLANNING |
| LIB-02 | Voglio aggiornare il progresso | +1 atomico e idempotente, vincoli e visualizzazione |
| LIB-03 | Voglio mantenere i completati | Cambio stato, date, filtri |
| LIB-04 | Voglio dare un voto personale | Decimali salvati correttamente in decimi, voto indipendente |
| LIB-05 | Voglio aggiungere preferiti e note | Persistenza privata e aggiornamento |
| RANK-01 | Voglio ordinare i miei anime | Ordine, posizione e tie-break corretti per voto |
| RANK-02 | Voglio filtrare i romance | Filtri genere, AND/OR, periodo, formato, stato |
| DASH-01 | Voglio riepilogo dell'attività | Conteggi reali e azioni rapide |
| ADMIN-01 | Voglio amministrare l'installazione | Django Admin configurato: utenti, ruoli, catalogo manuale, audit in sola lettura, ultimo Super Admin protetto, dati privati esclusi |
| OPS-01 | Voglio dati portabili | Export JSON completo dei propri dati (CSV in P1) |
| OPS-02 | Voglio proteggere il catalogo personale | Backup cifrato con chiave separata e prova di ripristino documentata |
| QA-01 | Voglio usarla anche da smartphone | Test 360 px, tastiera, axe e scenari di errore/conflitto |

**Backlog MVP-B (P0\*, dopo il gate provider):** CAT-03 voto esterno con fonte, scala e timestamp corretti e fallback se manca; RANK-03 ranking esterno con ambito veritiero e switch fonte. Non fanno parte del primo rilascio.

### 20.2 Backlog P1

TAG-01 tag personali; TAG-02 filtri tag/spoiler; RATE-01 valutazioni secondarie; REV-01 recensioni; RANK-04 ranking manuali; RANK-05 filtri salvati; RANK-06 differenza community e hidden gems; STAT-01 statistiche generi e attività; IMP-01 preview/commit import; OPS-03 export CSV; ADMIN-02 API admin JSON/UI admin dedicata solo se Django Admin risulterà insufficiente; UX-01 miglioramenti tema e rapidità; LIB-06 cronologia/rewatch se prioritario.

### 20.3 Backlog P2/P3

SOC-01 inviti e modalità registrazione; SOC-02 profilo e privacy; SOC-03 amicizia/blocco; SOC-04 voti amici; SOC-05 ranking amici; SOC-06 community interna e soglie; SOC-07 moderazione, notifiche e sospensione; SOC-08 confronto e compatibilità; SOC-09 liste condivise; DISC-01 raccomandazioni; PUB-01 revisione sicurezza e privacy, solo per eventuale apertura pubblica.

### 20.4 Regola di rilascio

Non attivare funzionalità social soltanto perché le tabelle esistono. Tutte le nuove feature sono disabilitate per default fino al superamento dei relativi test di autorizzazione e privacy. Non espandere il ranking esterno prima di avere confermato le condizioni del provider. **MVP-A deve poter essere rilasciato senza alcun provider esterno:** se un requisito P0 di MVP-A dipende da una fonte esterna, non è P0.

### 20.5 Criterio di successo e uso reale

Il progetto è riuscito quando l'autore usa l'app in modo continuativo per almeno 2–4 settimane (gestisce le proprie liste e i propri voti lì, senza tornare a fogli di calcolo), con test di isolamento e prova di restore verdi. Solo dopo si apre P1; le funzionalità social si avviano dopo feedback reale d'uso, non solo perché previste. Annotare in un diario breve i problemi d'uso incontrati per ordinarli in P1/P2.

## 21. Test e criteri di accettazione

### 21.1 Strategia

- **Backend unit (pytest):** conversione punteggi `Decimal` → decimi, filtri, spareggi e normalizzazione titoli, transizioni di stato, differenze, formule bayesiane, servizi di autorizzazione.
- **Backend integration (pytest-django, PostgreSQL reale via Testcontainers o servizio CI):** transazioni, CHECK/FK/unique, ownership, query di ranking con cursore e verifica `EXPLAIN` su dataset seed, API Django Ninja con sessione+CSRF, revoca sessioni, rate limit, permessi Django Admin.
- **Concorrenza (`backend/tests/concurrency/`):** +1 paralleli con chiavi diverse e retry della stessa chiave; due admin che tentano di retrocedere l'ultimo Super Admin; riordino concorrente di una collezione; conflitto di versione.
- **Contratto:** schema OpenAPI generato da Django e committato; client TS rigenerato in CI; drift check fallisce su qualunque differenza. Type checking Python (mypy/django-stubs consigliato sui service core) e TypeScript strict.
- **Frontend:** eslint + `tsc --noEmit`; Vitest solo per utilità/UI pura se utile; Playwright E2E per login, CSRF, aggiunta, progresso, voto, ranking, export, link admin e mobile 360 px; axe-core sulle schermate principali, percorso da tastiera; verifica che HTML e payload RSC non espongano dati privati.
- **Provider:** `FakeProvider` deterministico e fixture create per il progetto, nessuna dipendenza da rete o dati reali; errori/timeout simulati con mock HTTP (es. `respx`) nei test backend.
- **CI su ogni modifica:** Ruff, `manage.py check --deploy`, `makemigrations --check --dry-run`, pytest, OpenAPI drift check, eslint/tsc, build Next, Playwright, `pip-audit`/`npm audit`; scan immagini prima del rilascio.

### 21.2 Scenari funzionali

| ID | Scenario | Atteso |
|---|---|---|
| T01 | Primo avvio, utente non autenticato apre /library | Richiesta di login, nessun dato esposto |
| T02 | Registrazione in modalità privata | Creazione pubblica impedita anche chiamando API direttamente |
| T03 | Aggiunta dello stesso anime due volte | Un solo record per utente |
| T04 | Salvataggio voto 9,5, refresh | Stesso voto 9,5 |
| T05 | Voto fuori scala o progresso negativo | Richiesta respinta |
| T06 | Totale episodi sconosciuto | Progresso 7/? valido; nessun completamento implicito |
| T07 | +1 parallelo e retry con stessa chiave | Due azioni distinte contano due episodi; retry non duplica |
| T08 | Filtro Romance AND Comedy | Solo titoli con entrambi i generi |
| T09 | Filtro Romance OR Comedy | Titoli con almeno un genere, senza duplicati |
| T10 | Cambio ranking da personale a esterno (MVP-B) | Cambia fonte/ordine senza modificare voti personali |
| T11 | Punteggio mancante | Testo non disponibile, non 0; escluso dal ranking pertinente |
| T12 | Parità punteggio e cambio pagina | Ordine deterministico e posizione coerente |
| T13 | Provider offline / dati scaduti (MVP-B) | Liste e voti propri disponibili; fallback chiaro |
| T14 | Export proprio | Tutti i record personali previsti, nessun dato altrui |
| T15 | User prova a modificare ruolo | 403, nessuna modifica |
| T16 | Eliminazione ultimo Super Admin | Operazione impedita |
| T17 | Import ripetuto e caso ambiguo (P1) | Nessun duplicato; conferma necessaria |
| T18 | Voto cambia in ranking manuale (P1) | Posizione manuale resta invariata |
| T19 | Richiesta amicizia pendente (P2) | Nessun dato FRIENDS leggibile |
| T20 | Amicizia accettata, lista privata (P2) | Lista non visibile, dati FRIENDS consentiti visibili |
| T21 | Blocco o revoca privacy (P2) | Revoca immediata di contenuti e cache condivise |
| T22 | Aggregato sotto soglia (P2) | Dati insufficienti, nessuna statistica troppo granulare |
| T23 | Utente disattiva contributo (P2) | Media/conteggio aggiornati, voto personale invariato |
| T24 | Backup e restore su ambiente isolato | Liste, voti e integrità ripristinati |
| T25 | Mobile 360 px e navigazione tastiera | Funzioni principali utilizzabili, senza clipping; axe senza violazioni gravi sulle schermate principali |
| T26 | Mutazione senza CSRF o con token errato | 403 `CSRF_FAILED`, nessuna modifica; con sessione e token validi la stessa richiesta riesce |
| T27 | Logout, sospensione, reset password o cambio ruolo | Le richieste successive con il vecchio cookie ricevono 401; la riattivazione non ripristina le sessioni precedenti |
| T28 | A apre pagina SSR/RSC o endpoint Next di B / ispeziona payload e cache | Nessun dato privato di B in HTML, payload RSC, risposte Next, cache o messaggi d'errore |

### 21.3 Test di isolamento dati

Creare almeno tre utenti A, B, C oltre al Super Admin. A e B possono avere lo stesso anime nel catalogo ma voti differenti. C non è amico di nessuno. Verificare che:

- A non possa leggere o modificare la scheda `user_anime` di B manipolando ID e payload, né via API né tramite Server Components/route handler Next.
- I ranking personali di A e B differiscano correttamente; chiamate senza cookie o con cookie falsificato non restituiscano dati; una richiesta senza CSRF valido non modifichi nulla.
- Il ruolo Admin e il Super Admin non ottengano voti, note o liste private dal pannello Django Admin ordinario né dagli endpoint: i modelli personali non sono registrati o sono redatti; solo l'accesso tecnico dell'operatore al DB resta fuori dal controllo applicativo.
- I dati privati non appaiano in paginazione, esportazioni, dashboard, log, messaggi d'errore, proprietà JSON, HTML renderizzato, payload RSC di Next o cache SSR; ispezionare anche le risposte delle pagine, non solo le API.
- La revoca di sessione (logout, sospensione, cambio ruolo, reset password) renda immediatamente inutilizzabili i vecchi cookie; la riattivazione non riattivi sessioni precedenti.
- In P2, B condivida il proprio voto solo agli amici autorizzati; C non deve ricavarlo da risultati, aggregazioni o endpoint non consentiti.
- L'eliminazione account o il blocco non lasci dati leggibili tramite vecchie sessioni, link, cache o pagine SSR.

### 21.4 Definition of Done MVP-A

- [ ] Installazione documentata e riproducibile (Compose `proxy` + `web` + `api` + `db`), avvio senza account di default insicuri, `bootstrap_admin` documentato.
- [ ] Migrazioni Django pulite (`makemigrations --check`), OpenAPI e client TypeScript allineati (drift check verde), `manage.py check --deploy` pulito in produzione.
- [ ] Login/logout con sessioni DB revocabili, CSRF e MFA TOTP per il Super Admin in produzione; autorizzazione verificata con più account; test di isolamento verdi.
- [ ] Catalogo manuale utilizzabile e ricercabile (indice titoli normalizzati); decisione provider documentata in ADR (gate avviato, superato o chiuso) senza bloccare MVP-A.
- [ ] Watchlist, in visione, completati, pausa, abbandono, progresso atomico/idempotente, voti in decimi, note e preferiti persistenti.
- [ ] Ranking personale e filtri corretti con tie-break deterministico e cursore; dashboard, statistiche base e UI responsive/accessibile (WCAG 2.2 AA sulle schermate principali, axe verde).
- [ ] Django Admin minimo: utenti, ruoli, catalogo manuale, configurazione, audit in sola lettura, ultimo Super Admin protetto, dati privati esclusi; registrazione privata di default.
- [ ] Export JSON verificato; backup cifrato con chiave separata e prova di restore eseguita e registrata.
- [ ] Test principali verdi (unit, integrazione, concorrenza, E2E, drift); nessuna vulnerabilità critica nota non gestita; nessuna logica di dominio in Next e nessun segreto in `NEXT_PUBLIC_*`.
- [ ] Nessun dato dimostrativo presentato come reale; funzionalità P1/P2 non terminate disabilitate.
- [ ] README di avvio, manutenzione, troubleshooting e recovery; uso quotidiano avviato secondo §20.5.

**MVP-B** si considera concluso solo se il gate di §14.5 è superato e il ranking esterno dichiara ambito e limiti della fonte, con fallback verificato quando il provider è offline.

## 22. Decisioni aperte e rischi

### 22.1 Registro decisioni (ADR)

La direzione **backend Python/Django + frontend Next.js solo UI** è stata indicata dall'utente il 18 dicembre 2026 e si considera accettata in questo documento. I dettagli attuativi (libreria auth, Django Ninja, rate limiting, provider, ecc.) restano proposte da confermare in M0. Ogni decisione confermata diventa un ADR in `docs/adr/NNNN-titolo.md` con: stato (Proposta / Accettata / Sostituita), data, contesto, opzioni considerate, decisione, conseguenze. Una decisione Accettata si cambia solo con un nuovo ADR che la sostituisce, non con modifiche implicite al codice.

| Decisione | Default consigliato | Stato | Quando confermare |
|---|---|---|---|
| Architettura applicativa | Backend Django (dominio, auth, sessioni, admin, API OpenAPI) + frontend Next.js solo presentazione; PostgreSQL; stesso dominio via reverse proxy (§13.5) | Accettata (direzione utente, 18/12/2026); dettagli attuativi in ADR-001 | M0 |
| Nome e branding | AnimeRank, grafica originale dark viola | Proposta | M0 |
| Hosting | Docker Compose (`proxy`, `web`, `api`, `db`, worker opzionale), modalità privata, PostgreSQL | Proposta | M0 |
| Fonte anime | Adapter indipendente; MVP-A manuale; fonte attivata solo se il gate §14.5 è superato (MVP-B) | Proposta | M0 (gate bloccante) |
| Login e sessioni | Django unico proprietario: sessioni DB, cookie `__Host-` Secure/HttpOnly/SameSite Lax, CSRF; `django-allauth` headless (da verificare) o endpoint Ninja dedicati; Argon2; MFA TOTP per Super Admin | Proposta | M0–M1 |
| API e contratto | Django Ninja sotto `/api/v1`, OpenAPI generato, client TS generato, drift check in CI, nessuna logica di dominio in Next | Proposta | M0 |
| Rate limiting | Contatori in PostgreSQL (`django-axes` + throttle Ninja), niente Redis in MVP | Proposta | M0 |
| Ambito ranking esterno | Catalogo coperto dalla fonte, se supportato e autorizzato; ambito sempre dichiarato | Proposta | M0–M2 (MVP-B) |
| Voti | Scala 1–10, passo 0,1, salvati in decimi interi, principale indipendente | Proposta | M1–M3 |
| Export CSV | P1; P0 solo JSON | Proposta | M0 |
| Valutazioni secondarie | Facoltative, P1 | Proposta | M6 |
| Ranking manuale | Collezioni distinte dai ranking automatici, P1 | Proposta | M6 |
| Privacy | Tutto privato per default, pubblicazione opt-in | Proposta | M1 e M7 |
| Soglia community | 5 contributori, score ponderato opzionale m=10 | Proposta | M7 |
| Invitare amici | Modalità su invito, non pubblica | Proposta | M7 |
| Rewatch | Un record corrente nell'MVP e cicli successivi | Proposta | M6 |
| Titoli e lingua | UI italiana, titoli originali/inglesi/romanizzati in `anime_titles`, fallback disponibile | Proposta | M0 |
| Import | Prima export proprietario JSON, poi formati esterni ufficiali | Proposta | M6 |

### 22.2 Rischi

| Rischio | Impatto | Mitigazione |
|---|---|---|
| Fonte vieta un tracker indipendente | Alto | Gate bloccante M0 con ADR e matrice dati; MVP-A manuale indipendente; provider alternativo; niente scraping |
| Doppio runtime Django + Next: complessità operativa e contratto | Medio | Confini vincolanti §13.5, stesso dominio via proxy, niente logica in Next, OpenAPI + codegen + drift check, Compose unico; in M0 valutare l'attrito reale ed eventualmente ridurre a un solo runtime con ADR |
| Deriva contratto API o auth duplicata | Medio | Django unico proprietario di auth/dominio; client generato; drift check in CI; test E2E login/CSRF; code review sui confini |
| Dipendenza da punteggi/layout dei provider | Alto | Adapter e mapping ID interni; niente score artificiale; matrice dati per campo |
| Esposizione voti privati tramite API o rendering Next | Alto | Autorizzazione a livello risorsa in Django, test di isolamento anche su HTML/RSC/cache SSR, `no-store`, payload minimi |
| Perdita database o migrazione fallita | Alto | Backup cifrati con chiave separata, restore provati, strategia expand/contract, transazioni, release con recovery |
| Esposizione del server a Internet | Alto | Proxy HTTPS o VPN, aggiornamenti, segreti, rate limit, MFA Super Admin, scan dipendenze/immagini |
| Duplicati quando cambia provider | Medio | Identificativi canonici, matching verificato, mapping manuale |
| Ranking distorti da campioni piccoli | Medio | Conteggi, soglie, media e formula esplicita |
| Scope creep social o P1 | Medio | Feature flag, MVP-A con DoD, criterio d'uso §20.5 |
| Metadati incompleti (durata, episodi) | Medio | Campi nullabili, no stime spacciate per fatti |
| Poco spazio/RAM su NAS/VPS (build Next, due runtime) | Medio | Metriche, limiti, backup, build in CI o fuori dall'host, sizing verificato |

## 23. Riferimenti

- [AniList API — Terms of Use](https://docs.anilist.co/guide/terms-of-use) — restrizioni per tracker concorrenti, raccolta e memorizzazione; consultato il 18/12/2026.
- [AniList API — Introduction](https://docs.anilist.co/guide/introduction) — documentazione introduttiva della fonte; consultato il 18/12/2026.
- [TMDB API — FAQ](https://developer.themoviedb.org/docs/faq) — uso non commerciale e attribuzione; consultato il 18/12/2026.
- [Kitsu — JSON:API Documentation](https://hummingbird-me.github.io/api-docs/) — documentazione tecnica; non implica autorizzazione generalizzata al riutilizzo dei dati; consultato il 18/12/2026.
- [MyAnimeList API ufficiale](https://myanimelist.net/apiconfig/references/api/v2) — candidato da verificare con i relativi termini d'uso.
- [Jikan](https://jikan.moe/) — interfaccia non ufficiale, da non usare per aggirare i limiti dell'API ufficiale; candidato da verificare prima di un'integrazione.
- [Django](https://docs.djangoproject.com/), [Django Ninja](https://django-ninja.dev/), [django-allauth](https://docs.allauth.org/), [django-axes](https://django-axes.readthedocs.io/), [Next.js](https://nextjs.org/docs), [openapi-typescript](https://openapi-ts.dev/), [PostgreSQL](https://www.postgresql.org/docs/), [Docker Compose](https://docs.docker.com/compose/), [Playwright](https://playwright.dev/) — riferimenti per l'implementazione, da consultare per versioni correnti e compatibilità effettive.
- [OWASP ASVS](https://owasp.org/www-project-application-security-verification-standard/) — riferimento per verifica della sicurezza applicativa in fase di implementazione.

---

## Prossimo passo pratico

1. Scrivere gli ADR di M0: ADR-001 architettura Django + Next.js con confini §13.5; ADR auth/sessioni/CSRF (confronto `django-allauth` headless vs endpoint Ninja dedicati, con prova di revoca e MFA); ADR rate limiting; avvio del gate provider con responsabile e data. Confermare nome, hosting, scala voti ed export.
2. Creare lo scheletro del repository come in §13.3: backend Django (utente custom prima della prima migrazione), frontend Next.js, Caddy, PostgreSQL in Compose, schema OpenAPI + client TS generato e CI minima (lint, test, drift check).
3. Eseguire i due spike timeboxati di M0: (a) login → sessione → CSRF → MFA → logout/sospensione end-to-end da Next a Django; (b) query ranking personale con filtri, tie-break, cursore e `EXPLAIN`. Se il doppio runtime mostra attrito eccessivo, decidere con ADR entro M0.
4. Implementare schema MVP-A, `bootstrap_admin` e test di isolamento, CSRF e concorrenza; poi adapter manuale + `FakeProvider` con pochi anime dimostrativi chiaramente etichettati e convalidare il flusso completo Esplora → Watchlist → Visione → Completato → Voto → Ranking Romance.
5. Completare dashboard, Django Admin minimo, export JSON, backup cifrato con chiave separata, prova di restore e QA (E2E, axe, 360 px); distribuire in modalità privata e usare l'app per 2–4 settimane secondo §20.5.
6. Solo dopo: se il gate provider è superato, avviare MVP-B con provenienza e ambito dichiarati; poi P1 e funzionalità social in base al feedback reale.

**Risultato atteso:** un'app personale funzionante e controllabile, con backend Django proprietario di dominio, auth e admin, UI Next.js rapida e accessibile, una base multiutente e permessi già corretti, progettata per diventare gradualmente un tracker condiviso tra amici.
