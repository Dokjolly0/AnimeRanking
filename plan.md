# AnimeRank — Piano di progetto e specifica funzionale

> **Nome provvisorio:** AnimeRank  
> **Versione del documento:** 1.2 — 19 dicembre 2026  
> **Stato:** proposta rivista per lo sviluppo, non applicazione già implementata  
> **Destinazione:** web app responsive, inizialmente privata, predisposta per più utenti e self-hosting.  
> **Direzione architetturale e stack definitivo:** frontend Next.js + TypeScript (Tailwind CSS + shadcn/ui); backend Python/Django con API REST Django Ninja; autenticazione Django + `django-allauth`; PostgreSQL; reverse proxy Caddy; Docker Compose; test pytest + Playwright; monorepo Git. Dettagli e vincoli in §13.
>
> **Prossimo traguardo:** **AnimeRank v0.1 — Tracker personale**, comprendente ricerca e schede anime, voti esterni tramite fonte autorizzata, ranking generale e per genere, filtri combinabili, tracking, voti personali, preferiti, note, dashboard, export e backup (§20).

### Modifiche principali della versione 1.2

- **Roadmap per versioni v0.1 → v1.0** al posto della separazione MVP-A/MVP-B: il provider esterno viene cercato da subito, in parallelo alle fondamenta, e il **catalogo manuale diventa fallback**, non un traguardo separato da attendere. La v0.1 comprende i voti esterni tramite fonte autorizzata (§2, §14, §20).
- **Scope v0.1 asciugato:** subito autenticazione sicura, isolamento dati, ruoli/permessi, backup/ripristino, test, Docker Compose, ranking personale, export JSON; **rimandati** (non eliminati) registrazione pubblica, amicizie, ranking bayesiano, moderazione avanzata, ottimizzazioni premature delle query, worker dedicati, aggregati community e statistiche complesse.
- **Precisazioni recepite:** MFA obbligatoria anche per l'accesso a Django Admin (nessun bypass del login nativo); logout dalla sessione corrente distinto da logout da tutti i dispositivi; cursore di paginazione firmato e validato, non solo Base64; ruoli e permessi basati sull'auth nativa Django senza duplicazioni; aggiunta rapida di un anime mancante dall'interfaccia principale per il proprietario (§3, §6, §12, §16, §21).
- **Stack definitivo:** Caddy come reverse proxy, monorepo Git, `django-allauth` per l'autenticazione, pytest + Playwright per i test (§13, §18).
- **Rimozione di ridondanze e complessità non necessarie:** niente worker dedicato o coda in v0.1 (solo management command/cron), niente indici compositi o tuning avanzato prima di misurazioni reali, niente formula bayesiana prima di dati e consenso reali.

### Modifiche della versione 1.1 (storico)

- Passaggio dall'ipotesi Next.js full-stack a **Django + Next.js** con confini vincolanti: Django è l'unico proprietario di dominio, autenticazione, sessioni, admin e API; Next.js non accede al database e non implementa autenticazione (§13, §16).
- Provider esterno valutato con **gate documentato in ADR**, fallback manuale e verifica dell'API ufficiale MyAnimeList oltre a Jikan (§14).
- **Walking skeleton** e scope ridotto: admin tramite Django Admin personalizzato, export CSV spostato in P1, stime con incertezza dichiarata (§12, §19, §20).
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
- Assegnare un voto personale a ogni anime e confrontarlo con la valutazione della community esterna (in v0.1 tramite fonte autorizzata; il voto personale e il ranking personale restano indipendenti e utilizzabili anche se il provider non risponde).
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

Il progetto segue una **roadmap per versioni**, non una divisione in due MVP separati. La colonna "Versione" indica la prima release in cui una funzionalità è prevista; i requisiti rimandati restano nel piano e non vanno sviluppati prima che siano effettivamente necessari. Per brevità, nei capitoli funzionali successivi **P0** equivale a v0.1, **P1** a v0.2–v0.3, **P2** a v0.4–v0.5 e **P3** a dopo v1.0.

| Versione | Tema | Contenuto principale |
|---|---|---|
| **v0.1** | Tracker personale (MVP) | Account personale e Super Admin; ricerca e schede anime; watchlist e stati di visione; progresso episodi; voti personali decimali; voti esterni tramite fonte autorizzata; ranking generale e per genere; filtri combinabili; preferiti e note personali; dashboard; export JSON e backup |
| **v0.2** | Valutazioni avanzate | Valutazioni secondarie, tag personali e filtri per tag/spoiler |
| **v0.3** | Organizzazione e analisi | Ranking manuali, filtri salvati, statistiche avanzate, import ed export CSV |
| **v0.4** | Condivisione privata | Inviti, profili, amicizie, blocco e privacy per amici |
| **v0.5** | Community | Ranking community e confronto con gli amici, aggregati con consenso e soglie |
| **v1.0** | Piattaforma completa e stabile | Consolidamento delle funzionalità precedenti; funzionalità pubbliche solo se necessarie e con requisiti dedicati |

**Cosa è subito in v0.1 e cosa è rimandato.** Lo scopo è evitare overengineering senza cancellare funzionalità future:

| Subito in v0.1 | Rimandato (non prima che serva) |
|---|---|
| Autenticazione sicura (Django + `django-allauth`, MFA anche su Django Admin) | Registrazione pubblica |
| Isolamento dei dati degli utenti, ruoli e permessi tramite auth nativa Django | Amicizie e profili social |
| Backup e ripristino, export JSON, Docker Compose | Ranking bayesiano (v0.5 o futuro, solo con dati reali) |
| Test funzionali e di sicurezza | Moderazione avanzata |
| Ranking personale, preferiti, note, dashboard | Ottimizzazioni avanzate delle query e indici compositi |
| Catalogo esterno autorizzato + catalogo manuale di fallback con aggiunta rapida | Worker/queue dedicati |
| Ricerca anime, schede, filtri combinabili | Aggregati della community |
| | Statistiche complesse |

**Nota sul provider esterno.** La ricerca di un provider utilizzabile legittimamente parte in M0, in parallelo alle fondamenta, e l'integrazione con la fonte autorizzata è prevista nella **v0.1**: senza di essa il tracker richiederebbe di inserire a mano centinaia di titoli. Il **catalogo manuale è soprattutto un fallback** e un'utilità di aggiunta rapida, non un traguardo separato da completare prima di iniziare il provider. Il gate di §14.5 resta obbligatorio per l'attivazione in produzione; se nessuna fonte fosse autorizzata in tempo, lo sviluppo del fallback non si blocca e non vengono mostrati punteggi inventati, ma l'integrazione esterna resta un obiettivo aperto della v0.1 e non viene dichiarata conclusa.

| Funzionalità | Versione | Note |
|---|---|---|
| Account personale, login e logout | v0.1 | Primo account Super Admin; niente registrazione pubblica |
| Catalogo e ricerca da provider esterno autorizzato | v0.1 | Integrazione ricercata da M0 e prevista nella v0.1; gate §14.5 per l'attivazione in produzione |
| Catalogo manuale di fallback e aggiunta rapida | v0.1 | Record locali; il proprietario aggiunge un anime mancante dall'interfaccia principale |
| Scheda anime | v0.1 | Copertina, informazioni, stato personale; dati esterni solo se leciti |
| Watchlist, in visione, completati, in pausa, abbandonati | v0.1 | Stati mutuamente esclusivi |
| Progresso episodi | v0.1 | Aggiornamento rapido, atomico e persistente |
| Voto personale decimale | v0.1 | Facoltativo, scala 1–10, salvato in decimi interi |
| Voto della community esterna | v0.1 | Tramite fonte autorizzata; dati mancanti mostrati come non disponibili, mai inventati |
| Ranking generale e per genere (personale ed esterno) | v0.1 | Filtri combinabili; ambito e limiti della fonte dichiarati |
| Preferiti e note personali | v0.1 | Indipendenti dallo stato di visione |
| Dashboard essenziale | v0.1 | Liste, riepilogo, scorciatoie |
| Export JSON dei dati propri | v0.1 | Formato completo e versionato |
| Backup e ripristino documentati | v0.1 | Dump PostgreSQL cifrato, chiave gestita a parte, prova di restore registrata |
| Amministrazione minima (Django Admin + CLI) | v0.1 | Utenti, ruoli/permessi, configurazione, catalogo, audit in sola lettura, salute; dati privati esclusi |
| Valutazioni secondarie e tag personali | v0.2 | Privacy e gestione spoiler |
| Ranking manuale e salvataggio filtri | v0.3 | Separati dal voto numerico |
| Statistiche avanzate | v0.3 | Analisi dei gusti e confronti, dopo uso reale |
| Importazione liste esterne ed export CSV | v0.3 | Anteprima, associazione, deduplicazione; CSV con neutralizzazione formule |
| Eventuale UI admin dedicata o API admin JSON | Non pianificato | In v0.1 l'amministrazione passa da Django Admin; solo se necessaria in seguito |
| Inviti, profili e amicizie | v0.4 | Registrazione pubblica non necessaria |
| Voti e ranking degli amici, confronto | v0.5 | Solo dati autorizzati |
| Community interna aggregata | v0.5 | Consenso, soglie anti-identificazione; ranking bayesiano solo se necessario |
| Registrazione pubblica | Dopo v1.0 | Solo con verifica email, antiabuso, moderazione e requisiti privacy dedicati |
| Liste condivise e consigli | Dopo v1.0 | Collaborazione |
| Raccomandazioni personalizzate | Dopo v1.0 | Prima formule semplici, poi eventuali avanzamenti |

**Non obiettivi della v0.1:** registrazione pubblica, amicizie, chat, feed social, ranking bayesiano, aggregati community, statistica complessa, worker dedicati, streaming, download di episodi, gestione manga, monetizzazione, app mobile nativa, copia grafica di portali esistenti, catalogazione non autorizzata dell'archivio di un altro servizio.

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
| Modificare ruoli, gruppi/permessi e flag staff/superuser | Sì | No | No |
| Cambiare modalità di registrazione | Sì | No | No |
| Configurare provider e sistema | Sì | No | No |
| Accedere ai log amministrativi | Sì | Limitati alla moderazione | No |
| Gestire procedure di backup | Sì | No | No |
| Modificare voti e liste di un altro utente | No | No | No |
| Consultare liberamente note e liste private altrui | No | No | No |

**Implementazione senza duplicare i permessi.** La tabella sopra è la matrice funzionale, non un secondo archivio di ruoli: la fonte unica di verità è l'autenticazione nativa di Django (`Group`, `Permission`, `is_staff`, `is_superuser`).

- **Super Admin** = utente attivo con `is_superuser=True`, creato da `bootstrap_admin`; l'ultimo Super Admin attivo è protetto (§3.5).
- **Admin** = utente attivo con `is_staff=True` e appartenente al gruppo `Admin`, a cui una data migration assegna permessi Django espliciti per le sole azioni consentite (utenti ordinari, inviti in v0.4, moderazione in v0.5). Non può modificare `is_superuser`, `is_staff` di altri, gruppi, configurazione, provider o backup.
- **User** = utente attivo autenticato senza `is_staff`; opera solo sui propri dati tramite controlli di ownership in query e service.
- Il codice usa `user.has_perm(...)` e permission class Django Ninja che delegano a Django, più controlli object-level nello strato service/query. Non esistono costanti di permesso parallele, colonne `role` autorevoli né controlli sparsi `role == ...`. L'etichetta di ruolo mostrata in UI è derivata da `is_superuser`/`is_staff`/gruppi, non memorizzata come campo separato.
- Assegnazione di gruppi e flag `is_staff`/`is_superuser` passa da service dedicati con audit e protezioni gerarchiche; l'admin di Django modifica gruppi e permessi nativi, non un sistema parallelo.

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

Username unico (normalizzato), nome visualizzato, avatar opzionale, preferenza lingua, timezone e privacy. Il ruolo non è un campo separato: è derivato dai permessi/flag nativi di Django (§3.2). L'email non viene mai mostrata a visitatori. Stati: attivo, sospeso, in eliminazione. Una sospensione revoca tutte le sessioni; la riattivazione non riutilizza le vecchie sessioni. Nelle impostazioni l'utente dispone di due azioni distinte: logout dalla sessione corrente e logout da tutti i dispositivi. Prevedere recupero accesso e cambio credenziali coerenti con `django-allauth`.

### 3.5 Autenticazione, sessioni e CSRF (Django proprietario)

- **Unico proprietario:** identità, credenziali, sessioni, MFA, reset e logout appartengono a Django. Il frontend Next.js non usa Auth.js/next-auth, non conserva token in localStorage e non decide se un utente è autenticato: mostra solo lo stato restituito dall'API.
- **Sessioni:** sessioni Django su database (`SESSION_ENGINE` DB), revocabili server-side; cookie di sessione `Secure`, `HttpOnly`, `SameSite=Lax`, path `/`, nome con prefisso `__Host-` in produzione; durata e scadenza configurabili. Nessun JWT di sessione lato browser.
- **CSRF:** protezione CSRF nativa di Django attiva su ogni richiesta non sicura; il frontend legge il cookie CSRF non HttpOnly e invia `X-CSRFToken`; `CSRF_TRUSTED_ORIGINS` limitato esattamente a `APP_BASE_URL`. Nessuna deroga generale, nessun CORS aperto in produzione.
- **Implementazione:** **Django + `django-allauth`** come stack definitivo. In M0 si verifica la modalità headless/API della versione corrente per coprire login, logout, reset password, verifica email, MFA/TOTP ed eventuale OIDC; i relativi endpoint sono montati sotto `/api/v1/auth/` e documentati nello stesso schema OpenAPI. Eventuali endpoint Django Ninja aggiuntivi incapsulano service di `allauth`, non duplicano l'autenticazione.
- **MFA e Django Admin:** TOTP obbligatoria per il Super Admin in produzione e per **qualsiasi utente che acceda a Django Admin**, con codici di recupero salvati come hash. Il login nativo di Django Admin non passa da tutte le protezioni di `django-allauth`: va quindi **disabilitato o rediretto** al login dell'app, e l'accesso a `/admin/` deve richiedere sessione autenticata tramite `allauth` più MFA verificata (custom `AdminSite.has_permission`/middleware). Un account staff senza MFA non deve poter entrare in `/admin/` nemmeno conoscendo l'URL diretto o il form di login nativo. Test obbligatorio T30. Se la libreria non coprisse MFA nella versione scelta, integrare libreria mantenuta (es. django-otp) prima del rilascio.
- **Logout dalla sessione corrente:** `POST /api/v1/auth/logout` termina solo la sessione corrente e cancella il cookie; le altre sessioni dell'utente su altri dispositivi restano attive.
- **Logout da tutti i dispositivi:** `POST /api/v1/auth/logout-all` (e azione dedicata in Impostazioni con conferma "Esci da tutti i dispositivi") revoca tutte le sessioni dell'utente lato server.
- **Revoca per eventi di sicurezza:** sospensione, disattivazione, cambio permessi/ruolo, reset/cambio password e revoca amministrativa revocano **tutte** le sessioni lato server; la richiesta successiva con vecchio cookie riceve 401. La riattivazione non ripristina sessioni precedenti. Test obbligatori T27 (sessione corrente), T29 (tutti i dispositivi/eventi di sicurezza).
- **Password e recupero:** hashing moderno tramite Django con Argon2 preferito (libreria mantenuta, nessuna crittografia artigianale); policy ragionevole e messaggi neutri; recupero solo se l'email è configurata e verificata, altrimenti flusso amministrativo documentato.
- **Rate limiting:** login, reset, inviti e operazioni sensibili protetti con `django-axes` e throttle Django Ninja; contatori in PostgreSQL (condivisi tra i processi API), niente Redis nell'MVP. Risposte 429 con `Retry-After`; soglie configurabili e testate.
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
| Impostazioni | /settings | Account, privacy, logout ("Esci" / "Esci da tutti i dispositivi"), import/export |
| Community (P2) | /community | Amici, inviti, ricerca profili |
| Profilo condiviso (P2) | /users/[username] | Contenuti consentiti |
| Admin | /admin/ | Django Admin personalizzato: controllo di piattaforma |

Le route Next.js sono solo presentazione: controllo di accesso, ruoli e visibilità sono applicati da Django a ogni richiesta API. Le pagine possono essere renderizzate lato server (Server Components) o lato client, ma non contengono logica di dominio né accesso diretto al database. `/admin/` è servito da Django, non è una pagina Next nella v0.1.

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
- **Sessione e logout:** in Impostazioni le due azioni sono distinte e non ambigue: "Esci" chiude solo questo dispositivo; "Esci da tutti i dispositivi" richiede conferma esplicita e chiude tutte le sessioni. Dopo un logout la UI torna al login senza esporre dati in cache.
- **Performance percepita:** richieste di lettura aggregate nei Server Components di Next; nessun waterfall di fetch evitabile; skeleton immediato; prestazioni misurate, non dichiarate.

## 6. Catalogo ed esplorazione

### 6.1 Ricerca e schede

Ricerca per titolo italiano/inglese/originale, romanizzato e sinonimi disponibili. Trim della query, debounce lato client, paginazione lato server, nessuna richiesta per ogni singolo tasto. Risultati con titolo, copertina, anno, formato, stato e valutazione esterna disponibile.

L'utente aggiunge una scheda alla propria lista con un'azione esplicita. Il backend risolve l'identità dell'anime e impedisce duplicati per lo stesso riferimento provider. L'aggiunta non duplica i metadati per ogni utente.

**Aggiunta rapida di un anime mancante (v0.1, proprietario).** Se la ricerca non trova un titolo — perché il provider non lo copre, non risponde o non è configurato — il proprietario può creare subito un record manuale **dall'interfaccia principale** (Esplora o stato vuoto dei risultati), senza aprire Django Admin. Il permesso è del Super Admin (o di un permesso Django esplicito `catalog.add_anime`, se in futuro concesso). Il form rapido richiede il titolo e espone opzionalmente formato, anno, numero episodi, generi, durata e copertina; la creazione passa da `POST /api/v1/anime` con gli stessi service, validazione, deduplicazione e audit usati da Django Admin. Al salvataggio si torna al contesto di ricerca con il nuovo anime selezionabile e aggiungibile alla lista. Le copertine manuali non vengono scaricate da URL arbitrari: solo proxy/allowlist sicuri o upload controllato. I record manuali sono marcati `origin=MANUAL` e potranno essere associati a un provider solo tramite mapping curato, mai per solo titolo. Gli utenti senza permesso non vedono il form e ricevono 403 dall'API.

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

### 9.4 Stabilità degli aggregati (rimandato: non prima della v0.5)

Il ranking bayesiano **non fa parte della v0.1** né delle versioni v0.2–v0.4 e non va implementato finché non esistono dati reali, consenso e una necessità dimostrata. Nella community (v0.5) mostrare sempre numero di contributori e media semplice; solo in seguito, se utile, introdurre il punteggio bayesiano:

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

### 12.1 Amministrazione v0.1: Django Admin personalizzato + CLI

Nella v0.1 il pannello amministrativo è **Django Admin**, servito da Django su `/admin/`. Non si costruisce una UI admin in Next.js né una API admin JSON dedicata: eventuali `/api/v1/admin/*` e una UI dedicata sono rimandate a dopo la v0.1 e solo se Django Admin si rivelerà insufficiente.

- **Accesso, MFA e permessi:** si usano i gruppi e i permessi nativi di Django (§3.2), senza ruoli duplicati. Super Admin = utente `is_superuser=True`; Admin = `is_staff=True` + gruppo `Admin` con permessi limitati; nessun accesso a configurazione di sistema, gruppi/flag, provider o backup. **MFA TOTP è obbligatoria per chiunque acceda a `/admin/`, Super Admin compreso.** Il login nativo di `/admin/login/` è disabilitato o rediretto al flusso `django-allauth`; un custom `AdminSite`/middleware verifica sessione `allauth` + MFA verificata prima di consentire qualunque pagina admin (nessun bypass del form di login nativo). Sessioni revocate su sospensione/cambio permessi. Le azioni amministrative passano da service function testate, non da editing diretto di campi sensibili.
- **Dashboard:** template admin con conteggi (account attivi/sospesi, titoli del catalogo locale, ultimi errori di integrazione), stato DB e stato dell'ultimo backup letto da un registro sicuro.
- **Utenti:** ricerca, stato, sospensione/riattivazione (con logout di tutte le sessioni), revoca sessioni, gestione gruppi/permessi e `is_staff`/`is_superuser` solo da parte del Super Admin; blocco dell'ultimo Super Admin attivo anche su richieste concorrenti; conferma e audit per azioni rischiose; gerarchia (Admin non modifica Super Admin o altri Admin).
- **Configurazione:** modalità registrazione, provider attivo, feature flag, opzioni compatibili con i termini del provider; campi validati e modifiche registrate in audit; nessun segreto mostrato in chiaro (solo stato configurato/non configurato).
- **Catalogo locale:** gli stessi service di creazione/modifica record manuali sono usati dal form rapido nell'interfaccia principale (§6.1) e da Django Admin, che resta disponibile per correzioni, associazioni, merge con conferma e invalidazione cache consentita; nessuna modifica massiva non tracciata.
- **Audit:** append-only (nessun update/delete da admin né dall'ORM applicativo; permessi solo lettura/aggiunta, eventuale trigger DB a protezione). Campi: actor, azione, risorsa, esito, timestamp, request id; esclusi segreti, note personali, token e corpi di richieste sensibili. Retention configurabile e documentata.
- **Privacy nel pannello:** i modelli con dati personali (user_anime con note e voto, recensioni, collezioni private, preferenze) non sono registrati nell'admin oppure lo sono solo in forma redatta/aggregata; un Admin non può modificarli. Il pannello non è un lettore indiscriminato dei dati personali. L'operatore del server mantiene l'accesso tecnico al DB: non promettere cifratura end-to-end.
- **Backup:** stato ultimo backup, data/ora ed esito dell'ultima prova di restore; il restore avviene solo da CLI/documentazione su ambiente isolato, mai da endpoint web.

v0.4+: gestione inviti; v0.5: moderazione di contenuti pubblici, report di abuso, eventuali notifiche.

Operazioni tecniche di DB e backup restano riservate agli operatori del server e protette separatamente dalle sessioni web; i file statici dell'admin sono serviti da Caddy/Whitenoise dopo `collectstatic`. Anche `/admin/` imposta `Cache-Control: no-store` sulle pagine autenticate.

## 13. Architettura tecnica

### 13.1 Stack proposto (direzione accettata; dettagli M0 da confermare via ADR)

| Livello | Scelta | Motivazione |
|---|---|---|
| Backend, dominio, admin | Python + Django (versione LTS corrente verificata) | ORM, migrazioni, permessi nativi, CSRF, admin inclusi e mantenuti |
| API REST | Django Ninja (schema Pydantic) con OpenAPI generato e versionato | API tipizzate, validazione, documentazione e generazione client |
| Autenticazione | Django + `django-allauth` (MFA/TOTP anche su Django Admin) | Sessioni DB revocabili, login unico, protezione admin senza bypass del form nativo |
| Database / migrazioni | PostgreSQL + Django ORM e migrazioni Django | Relazioni, vincoli, aggregazioni, ricerca titoli indicizzata |
| Frontend / UI | Next.js + TypeScript, App Router | UI moderna e accessibile; solo presentazione e SSR, nessuna logica di dominio |
| UI kit | Tailwind CSS + componenti shadcn/ui personalizzati | Interfaccia originale, coerenza e accessibilità |
| Client API frontend | Client TypeScript generato da OpenAPI (`openapi-typescript` + `openapi-fetch` o equivalente) | Contratto unico, niente tipi duplicati a mano |
| Validazione | Pydantic/Django Ninja lato server; eventuale validazione client solo per UX | Enforcement sempre lato server; nessuno schema duplicato come fonte di verità |
| Background job | Management command lanciati da cron dell'host o manualmente; **nessun worker/queue dedicato in v0.1** | Semplicità; valutare Huey/Procrastinate/Django-Q2 solo dopo necessità misurate |
| Test | pytest + pytest-django + Playwright; PostgreSQL reale (Testcontainers o servizio Compose); axe-core; contract/drift check OpenAPI | Copertura backend, integrazione, E2E e contratto |
| Runtime | Python supportato dalla versione Django scelta + Node.js LTS compatibile con Next.js | Stabilità e portabilità |
| Packaging | `uv` (o equivalente) con lockfile Python + pnpm/npm con lockfile Node | Build riproducibili |
| Reverse proxy | Caddy | TLS automatico, routing per percorso, header di sicurezza; unico servizio esposto |
| Deployment | Docker Compose: `caddy`, `web` (Next.js), `api` (Django), `db` (PostgreSQL); solo il proxy è esposto | Self-hosting riproducibile |
| Repository | Monorepo Git: `backend/`, `frontend/`, `docs/`, script e configurazione deploy | Un solo storico, versioni allineate, code review unica |

Verificare prima di installare le versioni correnti e la compatibilità tra Django, Django Ninja, `django-allauth`/MFA, Next.js, client OpenAPI generato e runtime. Non assumere che una particolare modalità di auth, sessione o generatore sia supportata da una versione senza leggere la documentazione. La scelta Django + Next.js è un'architettura a due runtime: i vincoli in §13.5 esistono per non far crescere la complessità.

### 13.2 Architettura logica

```mermaid
flowchart TD
    B[Browser desktop / mobile] --> R["Caddy - reverse proxy HTTPS stesso dominio"]
    R -->|"/ e pagine UI"| W["Next.js frontend - solo UI e SSR"]
    R -->|"/api/v1, /admin, /static"| A["Django API + auth + admin"]
    W -->|"API interna per letture SSR, cookie inoltrato"| A
    A --> G[Sessioni, MFA, CSRF, autorizzazione]
    A --> T["Servizi di dominio: tracking, ranking, statistiche, export"]
    G --> DB[(PostgreSQL)]
    T --> DB
    T --> P[Adapter provider catalogo]
    P --> E[API esterna autorizzata]
    P --> C[Cache ammessa dal provider]
    C --> DB
    DB --> K[Backup cifrati, chiave gestita a parte]
```

- **Stesso dominio tramite Caddy:** `/api/v1/*`, `/admin/*` e `/static/*` vanno a Django; tutto il resto va a Next.js. Cookie di sessione e CSRF sono same-origin: nessun CORS aperto in produzione, nessun `SameSite=None`, nessun token in localStorage.
- **Next.js non accede al database**, non chiama i provider esterni, non detiene segreti e non implementa autenticazione. Per il rendering SSR legge l'API Django su rete interna inoltrando il cookie dell'utente, mai credenziali di servizio o impersonificazione.
- **Unica superficie di mutazione:** l'API Django Ninja. Le mutazioni partono dal browser verso `/api/v1` con `X-CSRFToken`; le Server Actions/route handler di Next, se usate, sono solo glue di presentazione e non contengono regole di dominio. Le regole di autorizzazione stanno esclusivamente in Django.
- **Contratto:** schema OpenAPI generato da Django e committato; la CI rigenera il client TypeScript e fallisce se il diff è non vuoto. Modifiche breaking solo con incremento di versione (`/api/v2`) o strategia additive documentata.
- **Sviluppo locale:** un reverse proxy locale (o `rewrites` di Next dev) espone frontend e API sullo stesso host; `CSRF_TRUSTED_ORIGINS` e `ALLOWED_HOSTS` contengono solo l'origine configurata, mai wildcard.
- **Sicurezza del browser:** Next imposta CSP con nonce e header di sicurezza per le pagine; Django imposta header, cookie e protezione CSRF per API/admin. Le immagini dei provider sono servite tramite proxy/allowlist, non tramite fetch arbitrario di URL forniti dall'esterno.
- **Monolite modulare Django:** nessun microservizio; le app Django separano domini e condividono servizi. **Nessun worker o coda dedicati in v0.1:** pulizia chiavi idempotenti scadute, cache provider scaduta e manutenzione sono management command lanciati da cron dell'host o manualmente. Un worker dedicato (Huey/Procrastinate/Django-Q2) si valuta solo quando esistono job frequenti misurati che lo richiedono.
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
6. **Nessun segreto nel frontend.** `DJANGO_SECRET_KEY`, `DATABASE_URL`, `CATALOG_API_KEY`, credenziali SMTP/provider e simili esistono solo nel container `api`. Solo variabili `NEXT_PUBLIC_*` strettamente pubbliche arrivano al browser.
7. **Immagini e URL remoti controllati.** `next/image` usa `remotePatterns` limitati all'host del proxy immagini dell'app; il proxy applica allowlist di host, blocco IP privati/loopback/link-local, limiti di dimensione, timeout e validazione dei redirect. Nessun fetch diretto di URL arbitrari.
8. **Un solo deploy logico.** Compose avvia `caddy`, `web`, `api` e `db` con health check; migrazioni, `collectstatic` e bootstrap sono passi del container `api`, non del frontend. Le due immagini possono essere aggiornate separatamente solo se il contratto API resta compatibile. Nessun worker dedicato nella v0.1.
9. **Fallback se M0 mostra attrito eccessivo.** Se gli spike dimostrano che il doppio runtime rende le fondamenta fragili, la decisione si registra in un ADR entro M0 scegliendo una riduzione a un solo runtime (Next full-stack oppure Django + template/HTMX) invece di accumulare eccezioni a questi confini.

## 14. Provider dei dati

### 14.1 Ricerca del provider in parallelo e catalogo manuale di fallback

Nella discussione iniziale era stata proposta AniList. La documentazione ufficiale [AniList: Terms of Use](https://docs.anilist.co/guide/terms-of-use), consultata il 18/12/2026, contiene però restrizioni sull'uso della sua API in tracker concorrenti non complementari, sull'archiviazione tramite API e sulla raccolta massiva di dati. **Il progetto non deve assumere che l'uso personale o gratuito renda automaticamente consentita questa integrazione.**

Prima di usare AniList per un tracker indipendente, verificare l'applicabilità delle condizioni e ottenere chiarimenti o autorizzazione quando necessaria. Non aggirare le restrizioni usando scraping, mirror o proxy. Non importare massivamente catalogo, sinossi, immagini o punteggi senza diritti adeguati.

**Regola di progetto:** la ricerca e la valutazione di un provider utilizzabile legittimamente è un'attività di **M0**, svolta **in parallelo** alle fondamenta, non dopo la conclusione del tracker. L'obiettivo è individuare una fonte per tempo e integrarla già nella **v0.1**, che comprende ricerca e schede anime, voti esterni e ranking dalla community esterna tramite provider autorizzato. Il **catalogo manuale è soprattutto un fallback** e un'utilità di aggiunta rapida: permette di procedere su schema, tracker, ranking personale e UI mentre il gate è in corso, e resta disponibile se il provider non risponde o non copre un titolo. Se il gate non è superato entro M2, nessun punteggio esterno viene inventato e il fallback resta usabile, ma l'integrazione con una fonte lecita resta un obiettivo aperto della v0.1 e non viene spostata a una versione separata. Esiti del gate: (a) fonte approvata con condizioni documentate; (b) fonte non idonea, si passa al candidato successivo; (c) sperimentazione limitata con feature flag spento in produzione.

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
- Chiamate HTTP solo dal backend Django (processi API o management command con httpx); il browser non parla mai con la fonte esterna.
- Richieste con timeout, limite di concorrenza, backoff con jitter su errori temporanei e rispetto dei limiti dichiarati, incluso Retry-After quando disponibile.
- Evitare retry su errori di autenticazione o richieste invalide.
- Se la policy consente cache: chiavi contenenti provider/query, scadenze configurabili; conservare solo campi ammessi. Se un dato scade, gestirne aggiornamento o rimozione secondo la policy.
- Copertine: nessun fetch diretto di URL arbitrari da `next/image`; usare proxy immagini del backend (o host del proxy) con allowlist di host, blocco IP privati/loopback/link-local, controllo di redirect, `Content-Type`, limiti di dimensione e timeout; rispettare attribuzione e condizioni su hotlink.
- Provider indisponibile: mantenere liste e voti personali, mostrare campi esterni mancanti o obsoleti solo se legittimamente disponibili.
- Non fondere schede di fonti diverse per solo titolo: usare mapping curati e identificatori stabili; preferire controllo umano nei casi ambigui.
- Test con adapter fittizio e fixture create per il progetto, non con interi dump non autorizzati.

### 14.5 Gate di accettazione provider (prerequisito per l'attivazione in produzione nella v0.1)

Per essere attivato in produzione, il provider deve superare un gate documentato in un ADR contenente: termini e data di consultazione; base d'uso dichiarata senza pretese di consulenza legale; attribuzione; diritti su immagini e metadati; matrice dati di §14.1 (campi utilizzabili, memorizzabili, TTL, link alla fonte); copertura reale di ricerca, ranking e filtri per genere/anno/stato; regole di cache e TTL; quote e limiti; gestione errori e revoca accesso; piano di uscita (export dati utente indipendente dal provider). Esiti ammessi: approvato, approvato con restrizioni, non idoneo. Il gate parte in M0, si conclude possibilmente entro M2 e procede in parallelo a M1–M2: non blocca lo sviluppo di tracker, UI e fallback manuale. Se nessuna fonte è idonea, il provider resta disabilitato con feature flag, non si simula la community reale e l'assenza della componente esterna nella v0.1 va registrata come rischio aperto, non nascosta come funzionalità completata.

## 15. Modello dati

Schema concettuale PostgreSQL gestito tramite Django ORM e migrazioni Django, con nomi indicativi in inglese. Il modello utente personalizzato (`users`) è definito prima della prima migrazione. PK = chiave primaria; FK = chiave esterna; UQ = univoco; CHECK = vincolo di controllo. I timestamp tecnici usano timestamptz/UTC; date personali prive di orario usano DATE.

### 15.1 Entità principali — v0.1

| Tabella | Campi essenziali | Vincoli e note |
|---|---|---|
| users | id PK, username, email, display_name, avatar_url, status, locale, timezone, is_active, is_staff, is_superuser, created_at, updated_at | Modello utente custom; nessuna colonna `role` autorevole: gruppi/permessi nativi Django (§3.2); username normalizzato UQ; email normalizzata UQ se usata per login/recupero; timezone IANA |
| auth_accounts / sessions | Tabelle gestite da Django auth/`django-allauth` + `django-axes` | Sessioni su database revocabili; logout corrente ≠ logout-all; segreti TOTP, codici di recupero e token protetti/hashati; sospensione, cambio password/permessi revocano tutte le sessioni |
| privacy_settings | user_id PK/FK, campi di visibilità (profilo, voti, liste, watchlist, statistiche, recensioni, ranking) e contributo aggregato con default PRIVATE/false | In v0.1 tutto è privato e non c'è UI di condivisione; i campi servono da v0.4, non vanno esposti prima |
| anime | id PK, origin (MANUAL/PROVIDER), title_display, title_original?, synopsis?, cover_url?, format?, release_status?, start_date?, end_date?, episode_count?, duration_minutes?, adult_content?, created_at, updated_at | Identità interna; `origin=MANUAL` per record creati da admin/quick-add; metadati persistiti solo se autorizzati, campi opzionali |
| anime_titles | id PK, anime_id FK, kind (DISPLAY/ORIGINAL/ENGLISH/ROMANIZED/SYNONYM), locale?, title, normalized_title | UQ(anime_id, kind, normalized_title); indice trigram (`pg_trgm`) su normalized_title per la ricerca; usato anche per il tie-break; popolato solo con titoli lecitamente persistibili |
| anime_external_refs | id PK, anime_id FK, provider, external_id, source_url?, fetched_at?, expires_at? | UQ(provider, external_id); mapping multiplo ammesso; nessun merge automatico per solo titolo |
| external_ratings | id PK, anime_external_ref_id FK, raw_score?, raw_scale_min?, raw_scale_max?, normalized_score?, vote_count?, popularity?, fetched_at, expires_at? | UQ(anime_external_ref_id); CHECK scala valida e normalized_score 0..10 quando presente; dati mancanti null, mai 0 |
| genres | id PK, slug, display_name | UQ(slug); display_name traducibile in UI mantenendo slug stabile |
| anime_genres | anime_id FK, genre_id FK | PK composta; associazione solo dove autorizzata |
| user_anime | id PK, user_id FK, anime_id FK, status, progress, score_tenths?, favorite, priority, started_on?, completed_on?, private_note?, version, created_at, updated_at | UQ(user_id, anime_id); CHECK score_tenths NULL o 10..100, progress >= 0, version >= 0 |
| user_activity | id PK, user_id FK, anime_id FK opzionale, event_type, payload_minimal, created_at | Eventi minimi per statistiche; niente segreti; retention e pulizia documentate |
| app_settings | id PK, registration_mode, provider_name, feature_flags, updated_at, updated_by FK | Singleton o config tipizzata; modifiche solo via service con audit |
| audit_logs | id PK, actor_user_id?, action, target_type, target_id?, outcome, request_id?, created_at | Append-only; traccia azioni privilegiate, senza segreti o note personali; retention definita |
| idempotency_keys | user_id FK, action_key, request_hash, response_status?, response_metadata, expires_at | UQ(user_id, action_key); scadenza e cleanup via management command/cron; stessa chiave con payload diverso → 409 |

Il campo anime.title_display rappresenta il titolo lecitamente persistibile necessario al tracker, ad esempio inserito dal proprietario o disponibile da un provider autorizzato al salvataggio. I titoli alternativi e i sinonimi ricercabili vivono in `anime_titles` (popolati dal catalogo manuale o da provider solo se la matrice dati li consente). Se i termini non permettono di salvare certi campi, recuperarli soltanto quando consentito e non metterli nel DB; il fallback manuale dev'essere indipendente.

Anime manuali: record con `origin=MANUAL` creati dal proprietario tramite il form rapido nell'interfaccia principale (§6.1) o da Django Admin, usando gli stessi service e l'audit. Gli utenti ordinari non modificano il catalogo comune; un catalogo manuale privato per singolo utente non fa parte della v0.1.

### 15.2 Entità aggiuntive — v0.2/v0.3 (P1)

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

Se si aggiungono watch_cycles, migrare il progresso iniziale nel primo ciclo senza perdere storia, e ridefinire esplicitamente le metriche sugli episodi complessivi. Tutti i campi `score_tenths` e `progress` delle tabelle P1 seguono gli stessi CHECK e la stessa conversione `Decimal` della v0.1.

### 15.3 Entità aggiuntive — v0.4/v0.5 e oltre (P2/P3)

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

- Indici di base in v0.1: chiavi esterne, vincoli unique, `user_anime(user_id, status)` e `user_anime(user_id, anime_id)`; `anime_titles` con indice trigram (`pg_trgm`) su `normalized_title` per la ricerca; `anime_genres(genre_id, anime_id)`; `anime_external_refs(provider, external_id)` unico; `idempotency_keys(expires_at)` per il cleanup; `audit_logs(created_at)`; `user_activity(user_id, created_at)`.
- **Ottimizzazioni avanzate rimandate:** nessun indice composito di ordinamento/tie-break, partizionamento, materializzazione, ricerca full-text multilingua o tuning con `EXPLAIN` in v0.1. Si introducono solo dopo misurazioni su dati reali e problemi dimostrati (v0.3 o successive); le query di ranking restano comunque corrette grazie a ordinamento e cursore deterministici.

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

- Management command lanciati da cron dell'host o manualmente (nessun worker dedicato in v0.1): eliminazione di `idempotency_keys` scadute; rimozione della cache provider scaduta secondo TTL; pulizia/aggregazione di `user_activity` oltre la retention configurabile (default documentato) mantenendo le statistiche derivabili.
- Cancellazione account: transazione unica che revoca le sessioni, rimuove i contributi aggregati, elimina o anonimizza i dati personali correlati (`user_anime`, note, recensioni, collezioni, tag, preferenze) preservando il catalogo condiviso e senza riferimenti orfani; `audit_logs` conserva solo il minimo necessario. Non cancellare l'ultimo Super Admin senza procedura di successione documentata. I backup seguono la retention dichiarata: non promettere cancellazione immediata da snapshot immutabili.
- Audit append-only: permessi applicativi solo inserimento/lettura, nessuna modifica o cancellazione da admin/ORM; eventuale trigger DB o ruolo DB dedicato a protezione; retention definita.
- Export e risposte contengono solo dati propri e mai segreti, token o dati altrui.

## 16. API interne e contratti

API JSON canonica sotto `/api/v1`, implementata con **Django Ninja**, documentata da uno schema **OpenAPI** generato e versionato. È l'unica superficie di mutazione del dominio: il frontend Next.js la consuma tramite il client TypeScript generato (§13.5); nessuna server action o route handler di Next contiene logica di dominio, accesso al DB o autorizzazione. I Server Components di Next possono leggere tramite URL interno inoltrando il cookie dell'utente. I percorsi sono indicativi e non indicano implementazione già esistente.

| Metodo e percorso | Funzione | Accesso |
|---|---|---|
| GET /auth/csrf | Assicura/restituisce il cookie CSRF per il client | Pubblico |
| POST /auth/login | Login tramite flusso `django-allauth` (credenziali e flow MFA), imposta cookie sessione e CSRF; rate limited | Pubblico |
| POST /auth/logout | Revoca **solo la sessione corrente** (questo dispositivo); le altre sessioni restano attive | Login |
| POST /auth/logout-all | Revoca **tutte le sessioni** dell'utente (tutti i dispositivi) | Login |
| POST /auth/password/reset/request | Avvia recupero con risposta neutra; rate limited | Pubblico |
| POST /auth/password/reset/confirm | Conferma reset con token monouso e revoca tutte le sessioni | Pubblico |
| GET /me | Profilo dell'utente corrente | Login |
| PATCH /me | Aggiorna profilo proprio | Login |
| GET /me/privacy | Leggi impostazioni proprie | Login |
| PATCH /me/privacy | Aggiorna privacy e contributo aggregato | Login, P2 |
| GET /anime/search?q=... | Ricerca paginata (provider autorizzato + catalogo manuale) | Login |
| GET /anime/:id | Scheda normalizzata e dati visibili | Login |
| POST /anime | Crea un record manuale di catalogo dal form rapido o admin; stessi service, validazione e audit | Super Admin o permesso Django `catalog.add_anime` |
| GET /library | Lista propria, filtri e paginazione | Login |
| PUT /library/:animeId | Crea/aggiorna record personale | Login, owner derivato dalla sessione |
| PATCH /library/:animeId | Aggiorna stato, voto, note, progresso | Login, owner |
| POST /library/:animeId/progress | Incremento atomico (Idempotency-Key) | Login, owner |
| DELETE /library/:animeId | Rimuovi dalla lista | Login, owner |
| GET /rankings?source=... | Ranking autorizzato, filtri | Login |
| GET /stats/me | Statistiche proprie | Login |
| GET /me/export | Export JSON completo dei propri dati (CSV in v0.3) | Login, owner |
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
| PATCH /admin/users/:id/permissions | Gestisce gruppi/permessi e flag `is_staff`/`is_superuser` tramite auth nativa Django | Super Admin |
| GET/PATCH /admin/settings | Configurazione di sistema | Super Admin |
| GET /admin/audit | Consultazione audit | Super Admin; admin solo se filtrato |
| POST /admin/invites | Crea invito | Permesso abilitato, v0.4 |

I percorsi di login, logout, logout-all, reset e MFA sono quelli esposti da `django-allauth` (o service che lo incapsulano), montati sotto `/api/v1/auth/` e documentati nello stesso schema OpenAPI: il contratto resta unico. Gli endpoint `/api/v1/admin/*` sono rimandati a dopo la v0.1 e servono solo se in futuro si creerà una UI admin dedicata; nella v0.1 l'amministrazione passa da Django Admin (§12.1).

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

Definire enumerazioni, filtri ammissibili, casi di incompatibilità (es. source=manual senza collectionId), limite massimo pagina (default 20, massimo 50) e **cursore keyset opaco e firmato**. Un base64url da solo non impedisce la manomissione: il payload `{sort, key, id, filtersHash}` viene serializzato con schema tipizzato, firmato lato server con HMAC (es. `django.core.signing` con salt dedicato e segreto server; nessuna chiave nel client) e codificato in base64url. A ogni richiesta il server verifica firma, schema, coerenza con ordinamento e filtri correnti prima di usare qualunque valore; cursore con firma non valida, payload malformato o filtri/sort incompatibili → 400 `INVALID_CURSOR`. I valori decodificati sono comunque passati solo come parametri tipizzati nella query, mai interpolati. Il cursore include chiave di ordinamento, tie-break e ID per un ordine stabile tra pagine; niente offset profondi. Se la fonte non supporta ricerche globali con quei filtri, dichiarare ambito e limitazioni; non usare un sottoinsieme per eguagliare l'intero ranking.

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
- Rifiuta campi non consentiti (schema Pydantic con campi extra vietati), ad esempio `is_superuser`, `is_staff`, `userId` o `role`.

Errori: 400 input invalido, 401 non autenticato, 403 non autorizzato o CSRF mancante, 404 per risorsa privata da non rivelare, 409 conflitto/versione obsoleta, 429 limiti, 502/503 provider indisponibile. Restituire codice stabile, messaggio utile e requestId, senza stack trace e dati interni.

### 16.3 Contratto comune, errori e concorrenza

- **Formato:** JSON UTF-8; date ISO 8601 (`YYYY-MM-DD` per campi DATE, RFC 3339 UTC per timestamp); ID stringa opachi; `null` distinto da 0 e da "non valutato"; campi sconosciuti rifiutati negli input (schema Pydantic `extra="forbid"`); limiti su dimensione corpo, query e paginazione.
- **Sessione e CSRF:** tutte le richieste mutanti richiedono cookie di sessione valido, `X-CSRFToken` uguale al cookie CSRF e `Origin`/`Referer` coerenti; in mancanza → 403 `CSRF_FAILED` senza effetti collaterali. Le risposte personali non sono cacheabili (`Cache-Control: private, no-store`). CORS disabilitato in produzione. Upload/import (v0.3): `multipart/form-data` con limite di dimensione, tipo atteso e nome file sanificato.
- **Paginazione:** cursore keyset firmato e validato come in §16.1; payload solo dopo verifica della firma; `INVALID_CURSOR` per firma, schema o filtri non coerenti; nessun dato del client usato come SQL o come chiave di cache condivisa.
- **Errori:** envelope unico con codice stabile, messaggio leggibile, `requestId` e eventuali dettagli non sensibili; nessuno stack trace, query SQL, nome tabella o dettaglio di risorsa privata. Codici: `VALIDATION_ERROR` 400, `INVALID_CURSOR` 400, `UNAUTHENTICATED` 401, `CSRF_FAILED` / `FORBIDDEN` 403, `NOT_FOUND` 404 (anche per risorse private altrui), `CONFLICT` / `VERSION_CONFLICT` 409, `RATE_LIMITED` 429 con `Retry-After`, `PROVIDER_UNAVAILABLE` 502/503, `INTERNAL_ERROR` 500. Esempio:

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
- **Admin API:** `/api/v1/admin/*` sono rimandati a dopo la v0.1 e non necessari nel primo rilascio; se introdotti seguono lo stesso envelope, autorizzazione tramite permessi Django e audit. Nella v0.1 l'amministrazione usa Django Admin.

## 17. Sicurezza, affidabilità e privacy tecnica

### 17.1 Checklist di sicurezza

- [ ] Autenticazione e sessioni gestite esclusivamente da **Django + `django-allauth`** (stack definitivo; modalità headless/API verificata in M0), con test end-to-end dal frontend Next.
- [ ] Password locali con hashing Django (Argon2 preferito, libreria mantenuta), policy ragionevole, nessuna password in chiaro, nessuna crittografia artigianale; eventuale OIDC opzionale via allauth.
- [ ] Cookie di sessione DB `Secure`, `HttpOnly`, `SameSite=Lax`, prefisso `__Host-` in produzione; cookie CSRF non HttpOnly; scadenza e rotazione configurate; nessun token in localStorage/sessionStorage.
- [ ] CSRF nativo Django attivo su tutte le mutazioni (`X-CSRFToken`), `CSRF_TRUSTED_ORIGINS` limitato a `APP_BASE_URL`, nessun CORS aperto; test T26.
- [ ] Reset password, inviti e verifica email con token monouso hashati, scadenza, rate limiting (`django-axes` + throttle Ninja con contatori su PostgreSQL) e risposte neutre anti-enumerazione.
- [ ] MFA TOTP obbligatoria in produzione per il Super Admin e per **qualsiasi utente che acceda a Django Admin** (allauth MFA/django-otp), codici di recupero hashati; consigliata per gli altri Admin; rivalutare i requisiti in caso di apertura pubblica.
- [ ] **Django Admin protetto esplicitamente dalla MFA:** login nativo `/admin/login/` disabilitato o rediretto al flusso `allauth`; `AdminSite.has_permission`/middleware richiede sessione `allauth` + MFA verificata; tentativo di accesso diretto a `/admin/` o al form nativo senza MFA respinto e testato (T30). Il login admin non deve mai aggirare `django-allauth`.
- [ ] Autorizzazione default deny in Django tramite gruppi e permessi nativi (`has_perm`, permission class Ninja) più object-level access control nelle query/service; nessuna duplicazione di ruoli/permessi o controllo fatto solo in Next.
- [ ] **Logout e revoca:** `logout` chiude solo la sessione corrente; `logout-all` chiude tutte le sessioni; sospensione, disattivazione, reset/cambio password e cambio permessi revocano tutte le sessioni lato server; il vecchio cookie riceve 401; test T27 e T29; la riattivazione non riattiva sessioni precedenti.
- [ ] Ultimo Super Admin attivo protetto anche su richieste concorrenti (lock transazionale); Admin non può toccare Super Admin, `is_superuser`/`is_staff` altrui o gruppi; tentativi di escalation registrati in audit.
- [ ] Schema Pydantic/Django Ninja con campi extra vietati; ORM Django parametrizzato (eventuali raw SQL solo con parametri); limiti su payload, file, query e paginazione; cursore firmato e validato; `manage.py check --deploy` pulito in produzione.
- [ ] Django Admin: modelli personali non registrati o redatti, permessi per gruppo, audit append-only, accesso admin con MFA e login nativo disabilitato/rediretto; nessun segreto in chiaro; test che Admin e Super Admin non leggano voti/note privati dal pannello ordinario.
- [ ] XSS: rendering sicuro del testo utente (nessun HTML non fidato), test dedicati; CSP con nonce in Next; header di sicurezza coerenti (HSTS, `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy`) applicati da proxy, Django e Next.
- [ ] SSRF e immagini: proxy/allowlist per copertine esterne, blocco IP privati/loopback/link-local, controllo redirect, `Content-Type`, dimensione e timeout; `next/image` con `remotePatterns` limitati al proxy dell'app; nessun fetch server-side di URL arbitrari forniti dall'utente.
- [ ] Segreti solo lato server (container `api`/backend Django): `DJANGO_SECRET_KEY`, `DATABASE_URL`, `CATALOG_API_KEY`, credenziali SMTP/provider; nessuna variabile sensibile in `NEXT_PUBLIC_*`; ambienti distinti; log strutturati con redazione di cookie, token, password e header sensibili.
- [ ] Dipendenze e immagini: lockfile Python e Node, `pip-audit`/`npm audit`, scan immagine (Trivy o equivalente), aggiornamenti periodici; nessuna vulnerabilità critica nota non gestita prima del deploy.
- [ ] Backup: cifratura con chiave separata, copia off-site, prova di restore periodica registrata; restore mai da endpoint web.
- [ ] Avvio: nessuna credenziale predefinita, bootstrap solo da CLI, registrazione privata di default; inviti validati server-side e consumati atomicamente quando introdotti (v0.4).

### 17.2 Principi privacy tecnica

- Le risorse appartengono all'account, non al browser o a un ID fornito dal client.
- Evitare telemetria di terze parti nella v0.1; logging minimo per salute e sicurezza.
- Esportazione self-service e procedura di cancellazione account; rimuovere i dati anche dagli aggregati e dai contenuti condivisi dove applicabile.
- Dati personali assenti dalle risposte delle pagine pubbliche e dai dati serializzati non necessari al client. I test di isolamento controllano anche HTML renderizzato e payload RSC/JSON delle pagine Next, non solo gli endpoint API.
- Nessun dato personale (liste, voti, note, statistiche) inviato ai provider esterni: le chiamate provider partono solo dal backend Django per metadati e ranking, mai per conto dell'utente.
- Non cache condivisa per voti personali, profili privati, note o amicizie; fetch SSR di Next con `no-store` per dati privati e nessuna cache CDN su pagine autenticate.
- Definire un'informativa e retention comprensibili prima di invitare utenti esterni. Per apertura pubblica, riesaminare obblighi privacy, gestione richieste utenti e policy di moderazione con competenza adeguata; il documento non certifica conformità normativa.

### 17.3 Qualità del servizio (target iniziali, da misurare)

- Funzioni locali (liste, voti, ranking del proprio catalogo): obiettivo risposta API Django p95 < 500 ms in condizioni normali, senza dipendenze esterne. Il rendering di pagina Next è misurato separatamente (tempo percepito), aggregando le letture nei Server Components ed evitando waterfall di fetch.
- Ricerca: mostrare feedback di caricamento subito; obiettivo < 2 s se il provider risponde normalmente; con catalogo manuale locale la ricerca resta rapida e indicizzata.
- UI utilizzabile a 360 px di larghezza senza overflow importante.
- Concorrenza iniziale: circa 1–20 utenti attivi con processi Gunicorn/Uvicorn e Next configurati di conseguenza, da verificare su hardware reale; il doppio runtime va misurato, non assunto gratuito.
- In caso di timeout esterno, restano utilizzabili almeno tracker e dati personali già presenti; l'API risponde con `PROVIDER_UNAVAILABLE` o campi obsoleti dichiarati, senza bloccare le funzioni locali.
- Nessun requisito di alta disponibilità/failover automatico per la v0.1 privata.
- Stato health separato: `/api/v1/health/live` e `/health/ready` su Django (risposte minime), `/healthz` su Next; metriche essenziali e log strutturati con rotazione e requestId correlabile tra proxy, Next e Django.
- Le soglie sono obiettivi proposti, non prestazioni misurate.

## 18. Deployment, backup e manutenzione

### 18.1 Opzione consigliata

Self-hosting via Docker Compose su VPS, mini-PC o NAS compatibile; alternativa cloud gestita se si preferisce ridurre l'amministrazione manuale. Un VPS pubblico richiede hardening e aggiornamenti; per accesso esclusivamente personale è possibile usare una VPN privata invece di esporre il servizio direttamente a Internet.

```text
Browser
  -> HTTPS / VPN
     -> Caddy - reverse proxy HTTPS, unico servizio esposto
        -> "/" e pagine UI             -> web: Next.js
        -> /api/v1, /admin/, /static/  -> api: Django (processi Gunicorn/Uvicorn)
             -> PostgreSQL (rete interna)
             -> provider esterno autorizzato, solo se configurato
        web: Next.js -> API Django via rete interna (INTERNAL_API_URL), cookie utente inoltrato
```

Container della v0.1:

- `caddy`: TLS automatico, routing per percorso, header di sicurezza, unico esposto pubblicamente.
- `web`: Next.js (build standalone, utente non root).
- `api`: Django con processi Gunicorn/Uvicorn; esegue `migrate`, `collectstatic` e comandi una tantum (bootstrap, cleanup) come processi separati.
- `db`: PostgreSQL su rete interna, senza porta pubblicata; volume persistente.

**Nessun worker o scheduler dedicato nella v0.1:** il cleanup (chiavi idempotenti, cache scaduta, retention minima) e il dump di backup usano management command/script lanciati da cron dell'host o manualmente. Un container worker/queue verrà aggiunto solo se in futuro nasceranno job frequenti che lo giustificano.

Container `api`, `web` e `db` comunicano solo sulla rete interna; il database non pubblica porte su Internet. Segreti forniti tramite file env non committato o secret store dell'host, mai nell'immagine; backup e chiavi di cifratura fuori dai container. I file statici dell'admin Django sono serviti da Whitenoise o da Caddy da volume; nessun dato persistente nel filesystem effimero dei container. `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` e cookie `__Host-` sono coerenti con `APP_BASE_URL`; health check di `api` e `web` condizionano l'avvio di Caddy.

### 18.2 Variabili d'ambiente (nomi interni indicativi)

```dotenv
# Container api (Django) - mai esposte al browser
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
2. Controlli: Ruff/format, `manage.py check --deploy`, `makemigrations --check --dry-run`, pytest (unit, integration, concurrency) su PostgreSQL reale (Testcontainers o servizio CI), generazione OpenAPI + drift check del client TypeScript, eslint + `tsc --noEmit`, Playwright E2E e axe selettivi, `pip-audit`/`npm audit`, scan immagini (Trivy o equivalente).
3. Build Next standalone e `collectstatic`; smoke test su staging/database di test.
4. Backup prima di migrazioni importanti.
5. Migrazioni applicate da un unico processo una tantum (`api`: `manage.py migrate --noinput`), fail-fast. Per modifiche incompatibili usare strategia expand/contract (espansione, backfill, rilascio N+1 di pulizia) invece di cambio distruttivo in un solo deployment.
6. Avvio delle nuove immagini; attesa health check di `api` e `web`; avvio di Caddy.
7. Smoke test: login con CSRF e cookie, logout sessione corrente e logout-all, revoca dopo sospensione, lista, modifica voto, ranking, export, accesso Django Admin previa MFA (e accesso diretto a `/admin/login/` respinto).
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

### 19.1 Export JSON (v0.1) e CSV (v0.3)

**v0.1:** export JSON versionato come formato completo, generato e scaricato dal backend Django (`GET /api/v1/me/export`) dietro sessione autenticata. Includere ID interni ed eventuali riferimenti esterni consentiti, dati propri di tracking, voto, stato, date, progressi, preferiti, note, tag e ranking quando disponibili. Non includere credenziali, token, dati altrui o catalogo esterno non esportabile. L'export è un'istantanea coerente dei dati dell'utente e non un backup del server.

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

**v0.3 (rimandato):** export CSV in UTF-8 come formato leggibile, con quoting corretto e neutralizzazione di formule spreadsheet in campi testuali non fidati. L'export, in entrambi i formati, non sostituisce il backup server, ma garantisce portabilità.

### 19.2 Import (v0.3)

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

La sequenza è proposta, non una stima garantita. Per uno sviluppatore individuale, durata indicativa in giornate di lavoro effettivo, escluse attese autorizzazioni provider e iterazioni di design. Le stime hanno incertezza ampia: buffer consigliato **50–100%**, da ricalibrare dopo M1 con dati reali. Priorità assoluta: ottenere presto lo **walking skeleton** (Esplora con provider o fallback manuale → Watchlist → Visione → Completato → Voto → Ranking, attraverso UI Next e API Django) e integrare il provider autorizzato entro la v0.1. La ricerca del provider parte in **M0 in parallelo** alle fondamenta e non aspetta la fine del tracker.

| Milestone / versione | Indicazione | Deliverable |
|---|---:|---|
| M0 — Fondamenta, decisioni, provider e spike | 3–5 gg | ADR (architettura, auth/sessioni/CSRF con MFA anche admin, rate limiting); **gate provider avviato**: candidati, matrice dati, termini e data di decisione; scaffold monorepo Django + Next + Caddy + PostgreSQL; schema v0.1 iniziale; wireframe desktop/mobile; due spike timeboxati: (a) login con sessione/CSRF/MFA/revoca end-to-end; (b) ranking con cursore firmato, tie-break e paginazione |
| M1 — Accesso e dati | 4–6 gg | Progetto Django, utente custom, migrazioni, `bootstrap_admin`, sessioni DB, CSRF, MFA anche su Django Admin, gruppi/permessi nativi, test di isolamento; prima pagina login Next collegata all'API |
| M2 — Catalogo, provider e ricerca | 5–8 gg | Adapter del provider autorizzato + `FakeProvider` + catalogo manuale di fallback; ricerca su `anime_titles`/pg_trgm; scheda anime; form rapido per il proprietario dall'UI principale; catalogo in Django Admin. Se il gate non è ancora chiuso, il fallback manuale sblocca M3–M4 ma l'integrazione provider resta obiettivo della v0.1 |
| M3 — Tracker | 4–7 gg | Watchlist, stati, progresso atomico idempotente, voti personali, note, preferiti; schermate Next collegate tramite client generato |
| M4 — Ranking, dashboard e statistiche di base | 4–7 gg | Ranking generale e per genere, personale ed esterno (se provider attivo), filtri combinabili AND/OR, spareggi e cursore; dashboard e statistiche di base (timezone utente) |
| M5 — Admin, export e rilascio v0.1 | 4–8 gg | Django Admin personalizzato (utenti/permessi nativi, catalogo, audit, salute), export JSON, Compose Caddy+web+api+db, backup cifrato e restore provato, QA/E2E + axe, deploy privato, test T01–T32 |
| **v0.1 — Tracker personale** | **24–41 gg indicativi; con buffer 50–100% ~36–82 gg** | MVP utilizzabile in privato: tracking, voti personali ed esterni (fonte autorizzata), ranking generale e per genere, filtri, preferiti/note, dashboard, export JSON, backup |
| v0.2 — Valutazioni avanzate e tag | Da stimare | Valutazioni secondarie, tag personali, filtri per tag/spoiler |
| v0.3 — Ranking manuali e statistiche avanzate | Da stimare | Ranking manuali, filtri salvati, statistiche avanzate, import, export CSV; ottimizzazioni query solo se misurate |
| v0.4 — Inviti, amicizie e privacy | Da stimare | Inviti, profili, amicizie, blocchi, privacy per amici |
| v0.5 — Community e confronto con gli amici | Da stimare | Ranking community e degli amici, aggregati con consenso e soglie; eventuale bayesiano solo se necessario; moderazione |
| v1.0 — Piattaforma completa e stabile | Da stimare | Consolidamento e stabilizzazione; eventuale apertura pubblica solo dopo requisiti dedicati |

### 20.1 Backlog v0.1 (primo rilascio)

| ID | As a user / admin | Esito verificabile |
|---|---|---|
| CORE-01 | Come sviluppatore voglio un avvio ripetibile | Compose Caddy+web+api+db, `.env.example`, migrazioni Django, schema OpenAPI + client TS generato, README |
| AUTH-01 | Come proprietario voglio creare il mio account | `bootstrap_admin` produce un Super Admin senza credenziali predefinite |
| AUTH-02 | Voglio accedere in sicurezza | Login/logout `django-allauth` con sessione DB e CSRF, route protette, pagine Next collegate |
| AUTH-03 | Voglio predisporre più utenti | Ogni query delle liste filtra per owner; test con due account e payload SSR/RSC |
| AUTH-04 | Voglio sessioni revocabili, MFA e mutazioni protette | Sospensione/reset/cambio permessi → 401 alla richiesta successiva; mutazione senza CSRF → 403; MFA TOTP attiva per Super Admin e accesso a Django Admin, con login nativo admin non aggirabile |
| AUTH-05 | Voglio distinguere logout corrente e globale | `logout` chiude solo la sessione corrente; `logout-all` revoca tutte le sessioni; azioni distinte in Impostazioni con conferma |
| CAT-01 | Voglio cercare gli anime | Risultati paginati da provider autorizzato e/o catalogo manuale; fallback chiaro se il provider non risponde |
| CAT-02 | Voglio aprire una scheda | Informazioni disponibili e azioni personali funzionanti |
| CAT-03 | Voglio vedere il voto esterno | Fonte, scala e timestamp corretti da provider autorizzato; "Non disponibile" se manca, mai 0 inventato |
| CAT-04 | Come proprietario voglio aggiungere subito un anime mancante | Form rapido in Esplora/empty state crea un record `origin=MANUAL` via API con validazione e audit, visibile e aggiungibile alla lista; non proprietario → 403 |
| LIB-01 | Voglio creare la watchlist | Aggiunta senza duplicati, stato PLANNING |
| LIB-02 | Voglio aggiornare il progresso | +1 atomico e idempotente, vincoli e visualizzazione |
| LIB-03 | Voglio mantenere i completati | Cambio stato, date, filtri |
| LIB-04 | Voglio dare un voto personale | Decimali salvati correttamente in decimi, voto indipendente |
| LIB-05 | Voglio aggiungere preferiti e note | Persistenza privata e aggiornamento |
| RANK-01 | Voglio ordinare i miei anime | Ranking generale e per genere; ordine, posizione e tie-break corretti per voto |
| RANK-02 | Voglio filtrare i romance | Filtri combinabili: genere, AND/OR, periodo, formato, stato |
| RANK-03 | Voglio confrontare con l'esterno | Ranking esterno con ambito veritiero e switch fonte, se il provider autorizzato lo supporta |
| DASH-01 | Voglio riepilogo dell'attività | Conteggi reali e azioni rapide |
| ADMIN-01 | Voglio amministrare l'installazione | Django Admin configurato: utenti e gruppi/permessi nativi, catalogo, audit in sola lettura, ultimo Super Admin protetto, dati privati esclusi, MFA obbligatoria |
| OPS-01 | Voglio dati portabili | Export JSON completo dei propri dati (CSV in v0.3) |
| OPS-02 | Voglio proteggere il catalogo personale | Backup cifrato con chiave separata e prova di ripristino documentata |
| QA-01 | Voglio usarla anche da smartphone | Test 360 px, tastiera, axe e scenari di errore/conflitto |

### 20.2 Backlog v0.2/v0.3

- **v0.2:** RATE-01 valutazioni secondarie; TAG-01 tag personali; TAG-02 filtri tag/spoiler; REV-01 recensioni (se ancora utili dopo l'uso reale della v0.1).
- **v0.3:** RANK-04 ranking manuali; RANK-05 filtri salvati; RANK-06 differenza community e hidden gems; STAT-01 statistiche avanzate di generi e attività; IMP-01 preview/commit import; OPS-03 export CSV; LIB-06 cronologia/rewatch se prioritario; PERF-01 ottimizzazioni query solo dopo misurazioni.

### 20.3 Backlog v0.4/v0.5 e oltre

- **v0.4:** SOC-01 inviti; SOC-02 profilo e privacy per amici; SOC-03 amicizie, richieste e blocchi.
- **v0.5:** SOC-04 voti degli amici; SOC-05 ranking amici; SOC-06 community interna con consenso e soglie; SOC-07 moderazione e report; SOC-08 confronto e affinità. Ranking bayesiano solo se i dati reali lo richiedono.
- **Dopo v1.0 / solo se necessario:** ADMIN-02 API admin JSON o UI admin dedicata; SOC-09 liste condivise; DISC-01 raccomandazioni; PUB-01 registrazione pubblica e revisione sicurezza/privacy dedicata.

### 20.4 Regola di rilascio

Non attivare funzionalità rimandate solo perché le tabelle esistono. Tutte le funzionalità rimandate sono disabilitate per default fino a quando non entrano nella versione prevista e non superano i relativi test di autorizzazione e privacy. I dati esterni si attivano solo dopo il gate provider (§14.5); nessun punteggio viene inventato. **La v0.1 punta a includere il provider autorizzato:** se il gate non è superato, il fallback manuale mantiene l'app utilizzabile ma l'integrazione esterna resta un obiettivo aperto e un rischio registrato, non un requisito silenziosamente cancellato.

### 20.5 Criterio di successo e uso reale

Il progetto è riuscito quando l'autore usa la v0.1 in modo continuativo per almeno 2–4 settimane (gestisce le proprie liste e i propri voti lì, senza tornare a fogli di calcolo e senza dover inserire manualmente ogni titolo), con test di isolamento e prova di restore verdi. Solo dopo si apre la v0.2; le funzionalità rimandate si avviano dopo feedback reale d'uso, non solo perché previste. Annotare in un diario breve i problemi d'uso incontrati per ordinarli nelle versioni successive.

## 21. Test e criteri di accettazione

### 21.1 Strategia

- **Backend unit (pytest):** conversione punteggi `Decimal` → decimi, filtri, spareggi e normalizzazione titoli, transizioni di stato, differenze, validazione/firma del cursore, service di autorizzazione. Eventuali formule avanzate (bayesiano) si testano solo quando introdotte.
- **Backend integration (pytest-django, PostgreSQL reale via Testcontainers o servizio CI):** transazioni, CHECK/FK/unique, ownership, query di ranking con cursore firmato e paginazione stabile (nessun gate `EXPLAIN` in v0.1), API Django Ninja con sessione+CSRF, logout corrente e logout-all, revoca sessioni, rate limit, MFA e permessi Django Admin. Ottimizzazioni e `EXPLAIN` solo ad hoc se una query risulta lenta.
- **Concorrenza (`backend/tests/concurrency/`):** +1 paralleli con chiavi diverse e retry della stessa chiave; due admin che tentano di retrocedere l'ultimo Super Admin; riordino concorrente di una collezione; conflitto di versione.
- **Contratto:** schema OpenAPI generato da Django e committato; client TS rigenerato in CI; drift check fallisce su qualunque differenza. Type checking Python (mypy/django-stubs consigliato sui service core) e TypeScript strict.
- **Frontend:** eslint + `tsc --noEmit`; Playwright E2E per login, CSRF, logout corrente/globale, aggiunta, progresso, voto, ranking, export, link admin e mobile 360 px; axe-core sulle schermate principali, percorso da tastiera; verifica che HTML e payload RSC non espongano dati privati.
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
| T10 | Cambio ranking da personale a esterno (con provider configurato) | Cambia fonte/ordine senza modificare voti personali |
| T11 | Punteggio mancante | Testo non disponibile, non 0; escluso dal ranking pertinente |
| T12 | Parità punteggio e cambio pagina | Ordine deterministico e posizione coerente |
| T13 | Provider offline / dati scaduti (con provider configurato) | Liste e voti propri disponibili; fallback chiaro |
| T14 | Export proprio | Tutti i record personali previsti, nessun dato altrui |
| T15 | Utente non privilegiato prova a modificare flag/permessi (`is_staff`, `is_superuser`, gruppi) o dati altrui | 403, nessuna modifica |
| T16 | Eliminazione ultimo Super Admin | Operazione impedita |
| T17 | Import ripetuto e caso ambiguo (v0.3) | Nessun duplicato; conferma necessaria |
| T18 | Voto cambia in ranking manuale (v0.3) | Posizione manuale resta invariata |
| T19 | Richiesta amicizia pendente (v0.4) | Nessun dato FRIENDS leggibile |
| T20 | Amicizia accettata, lista privata (v0.4) | Lista non visibile, dati FRIENDS consentiti visibili |
| T21 | Blocco o revoca privacy (v0.4) | Revoca immediata di contenuti e cache condivise |
| T22 | Aggregato sotto soglia (v0.5) | Dati insufficienti, nessuna statistica troppo granulare |
| T23 | Utente disattiva contributo (v0.5) | Media/conteggio aggiornati, voto personale invariato |
| T24 | Backup e restore su ambiente isolato | Liste, voti e integrità ripristinati |
| T25 | Mobile 360 px e navigazione tastiera | Funzioni principali utilizzabili, senza clipping; axe senza violazioni gravi sulle schermate principali |
| T26 | Mutazione senza CSRF o con token errato | 403 `CSRF_FAILED`, nessuna modifica; con sessione e token validi la stessa richiesta riesce |
| T27 | Logout della sessione corrente (un dispositivo) | `POST /auth/logout` invalida solo il cookie corrente; una seconda sessione dello stesso utente su un altro dispositivo resta attiva e utilizzabile |
| T28 | A apre pagina SSR/RSC o endpoint Next di B / ispeziona payload e cache | Nessun dato privato di B in HTML, payload RSC, risposte Next, cache o messaggi d'errore |
| T29 | Logout da tutti i dispositivi o evento di sicurezza | `logout-all`, sospensione, reset password o cambio permessi revocano tutte le sessioni; i vecchi cookie ricevono 401; la riattivazione non ripristina le sessioni precedenti |
| T30 | Accesso a Django Admin senza MFA | Utente staff autenticato ma senza MFA, o accesso diretto a `/admin/login/`, viene respinto/rediretto al flusso `allauth`; con MFA verificata l'accesso riesce; nessun bypass del form nativo |
| T31 | Proprietario aggiunge un anime mancante dall'interfaccia principale | Il form rapido crea un record `origin=MANUAL` visibile e aggiungibile alla lista, registrato in audit; chiamata di un non proprietario → 403; URL copertina non ammesso rifiutato |
| T32 | Cursore di paginazione manomesso o incompatibile | Payload o firma alterati → 400 `INVALID_CURSOR`; cursore valido funziona; sort/filtri incoerenti rifiutati; nessun valore del client finisce in query non parametrizzate |

### 21.3 Test di isolamento dati

Creare almeno tre utenti A, B, C oltre al Super Admin. A e B possono avere lo stesso anime nel catalogo ma voti differenti. C non è amico di nessuno. Verificare che:

- A non possa leggere o modificare la scheda `user_anime` di B manipolando ID e payload, né via API né tramite Server Components/route handler Next.
- I ranking personali di A e B differiscano correttamente; chiamate senza cookie o con cookie falsificato non restituiscano dati; una richiesta senza CSRF valido non modifichi nulla.
- Il gruppo Admin e il Super Admin non ottengano voti, note o liste private dal pannello Django Admin ordinario né dagli endpoint: i modelli personali non sono registrati o sono redatti; nessun accesso a `/admin/` senza MFA verificata; solo l'accesso tecnico dell'operatore al DB resta fuori dal controllo applicativo.
- I dati privati non appaiano in paginazione, esportazioni, dashboard, log, messaggi d'errore, proprietà JSON, HTML renderizzato, payload RSC di Next o cache SSR; ispezionare anche le risposte delle pagine, non solo le API.
- `logout` chiude solo la sessione corrente; `logout-all` e gli eventi di sicurezza (sospensione, cambio permessi, reset password) rendono immediatamente inutilizzabili tutti i vecchi cookie; la riattivazione non riattiva sessioni precedenti.
- In v0.4/v0.5, B condivida il proprio voto solo agli amici autorizzati; C non deve ricavarlo da risultati, aggregazioni o endpoint non consentiti.
- L'eliminazione account o il blocco non lasci dati leggibili tramite vecchie sessioni, link, cache o pagine SSR.

### 21.4 Definition of Done v0.1

- [ ] Installazione documentata e riproducibile (Compose `caddy` + `web` + `api` + `db`), avvio senza account di default insicuri, `bootstrap_admin` documentato; nessun worker dedicato necessario.
- [ ] Migrazioni Django pulite (`makemigrations --check`), OpenAPI e client TypeScript allineati (drift check verde), `manage.py check --deploy` pulito in produzione.
- [ ] Login/logout `django-allauth` con sessioni DB revocabili, CSRF, logout corrente distinto da logout-all; MFA TOTP per il Super Admin e per qualunque accesso a Django Admin, con login nativo admin non aggirabile; autorizzazione verificata con più account e permessi nativi Django; test di isolamento verdi.
- [ ] Catalogo e ricerca utilizzabili da provider autorizzato e dal fallback manuale; gate provider documentato in ADR (superato, in corso o non idoneo con rischio registrato); form rapido di aggiunta anime mancante funzionante per il proprietario.
- [ ] Watchlist, in visione, completati, pausa, abbandono, progresso atomico/idempotente, voti in decimi, note e preferiti persistenti.
- [ ] Ranking generale e per genere, personale ed esterno (se provider attivo), filtri combinabili corretti, tie-break deterministico e cursore firmato; dashboard, statistiche di base e UI responsive/accessibile (WCAG 2.2 AA sulle schermate principali, axe verde).
- [ ] Django Admin minimo con gruppi/permessi nativi: utenti, ruoli/permessi, catalogo, configurazione, audit in sola lettura, ultimo Super Admin protetto, dati privati esclusi; registrazione privata di default.
- [ ] Export JSON verificato; backup cifrato con chiave separata e prova di restore eseguita e registrata.
- [ ] Test principali verdi (unit, integrazione, concorrenza, E2E, drift, T01–T32); nessuna vulnerabilità critica nota non gestita; nessuna logica di dominio in Next e nessun segreto in `NEXT_PUBLIC_*`.
- [ ] Nessun dato dimostrativo presentato come reale; funzionalità rimandate (v0.2+) non attivate prima del tempo.
- [ ] README di avvio, manutenzione, troubleshooting e recovery; uso quotidiano avviato secondo §20.5.

**Nota v0.1:** il provider esterno autorizzato fa parte dell'obiettivo della v0.1. Se il gate non è superato entro il rilascio, il fallback manuale consente comunque di usare l'app ma la parte esterna va dichiarata come obiettivo aperto nel registro rischi, senza spostarla silenziosamente di versione né simulare dati.

## 22. Decisioni aperte e rischi

### 22.1 Registro decisioni (ADR)

Lo **stack definitivo** (Next.js + TypeScript con Tailwind CSS e shadcn/ui; Django con API REST Django Ninja; Django + `django-allauth`; PostgreSQL; Caddy; Docker Compose; pytest + Playwright; monorepo Git), la **roadmap per versioni v0.1–v1.0** e le precisazioni su MFA per Django Admin, logout corrente/globale, cursore firmato, ruoli nativi Django e aggiunta rapida del catalogo sono stati indicati dall'utente il 19 dicembre 2026 e si considerano accettati. Restano proposte da confermare in M0 solo i dettagli attuativi (es. modalità headless di `django-allauth`, provider specifico, soglie di rate limiting). Ogni decisione confermata diventa un ADR in `docs/adr/NNNN-titolo.md` con: stato (Proposta / Accettata / Sostituita), data, contesto, opzioni considerate, decisione, conseguenze. Una decisione Accettata si cambia solo con un nuovo ADR che la sostituisce, non con modifiche implicite al codice.

| Decisione | Default consigliato | Stato | Quando confermare |
|---|---|---|---|
| Architettura e stack applicativo | Frontend Next.js + TypeScript (Tailwind CSS + shadcn/ui); backend Django + API REST Django Ninja; autenticazione Django + `django-allauth`; PostgreSQL; Caddy; Docker Compose; pytest + Playwright; monorepo Git; stesso dominio via reverse proxy (§13.5) | Accettata (direzione utente, 19/12/2026); dettagli attuativi in ADR-001 | M0 |
| Nome e branding | AnimeRank, grafica originale dark viola | Proposta | M0 |
| Hosting e container | Docker Compose (`caddy`, `web`, `api`, `db`), modalità privata, PostgreSQL; nessun worker dedicato in v0.1 | Accettata per lo stack; dettagli hosting in ADR M0 | M0 |
| Fonte anime | Ricerca provider in parallelo da M0; fonte autorizzata integrata nella v0.1; catalogo manuale fallback + aggiunta rapida; gate §14.5 per l'attivazione in produzione | Proposta | M0 (gate) / M2 (integrazione) |
| Login, MFA e logout | Django + `django-allauth`, sessioni DB, cookie `__Host-` Secure/HttpOnly/SameSite Lax, CSRF, Argon2; MFA TOTP obbligatoria per Super Admin e per qualunque accesso a Django Admin (login nativo admin disabilitato/rediretto, nessun bypass); logout sessione corrente distinto da logout-all | Accettata (stack e requisiti utente, 19/12/2026); modalità headless da verificare in M0 | M0–M1 |
| Ruoli e permessi | Auth nativa Django (`Group`, `Permission`, `is_staff`, `is_superuser`) come unica fonte; nessuna colonna `role` autorevole né permessi duplicati | Accettata (requisito utente, 19/12/2026) | M0–M1 |
| API e contratto | Django Ninja REST sotto `/api/v1`, OpenAPI generato, client TS generato, drift check in CI, nessuna logica di dominio in Next | Accettata (stack definitivo); dettagli OpenAPI in ADR M0 | M0 |
| Paginazione | Cursore keyset opaco firmato con HMAC e validato (schema, firma, filtri/sort); payload usato solo dopo verifica; 400 `INVALID_CURSOR` | Accettata (requisito utente, 19/12/2026) | M0–M2 |
| Rate limiting | Contatori in PostgreSQL (`django-axes` + throttle Ninja), niente Redis in v0.1 | Proposta | M0 |
| Ambito ranking esterno | Catalogo coperto dalla fonte, se supportato e autorizzato; ambito sempre dichiarato; nella v0.1 se il gate è superato | Proposta | M0–M2 |
| Voti | Scala 1–10, passo 0,1, salvati in decimi interi, principale indipendente | Proposta | M1–M3 |
| Export CSV | v0.3; v0.1 solo JSON | Proposta | M0 |
| Valutazioni secondarie | Facoltative, v0.2 | Proposta | v0.2 |
| Ranking manuale | Collezioni distinte dai ranking automatici, v0.3 | Proposta | v0.3 |
| Privacy | Tutto privato per default; condivisione opt-in da v0.4 | Proposta | M1 / v0.4 |
| Community e soglia | Media semplice con soglia 5 contributori in v0.5; ranking bayesiano rimandato, solo se necessario su dati reali | Proposta | v0.5 / dopo |
| Invitare amici | Modalità su invito da v0.4; registrazione pubblica non prima di dopo v1.0 | Proposta | v0.4 |
| Rewatch | Un record corrente in v0.1; cicli successivi in v0.3 se prioritario | Proposta | v0.3 |
| Titoli e lingua | UI italiana; titoli originali/inglesi/romanizzati in `anime_titles`, fallback disponibile | Proposta | M0 |
| Import | Prima export proprietario JSON in v0.1; import esterni in v0.3 | Proposta | v0.3 |
| Worker dedicati | Nessun worker/queue in v0.1: management command e cron dell'host; rivalutare solo con necessità misurate | Accettata (rimandato, 19/12/2026) | Dopo v0.1 |

### 22.2 Rischi

| Rischio | Impatto | Mitigazione |
|---|---|---|
| Fonte vieta un tracker indipendente o nessun provider idoneo entro M2 | Alto | Ricerca provider in parallelo da M0; gate con ADR e matrice dati; fallback manuale + quick-add sempre utilizzabili; provider alternativo; niente scraping; se il gate resta aperto, rischio registrato e obiettivo esterno v0.1 dichiarato non concluso |
| Doppio runtime Django + Next: complessità operativa e contratto | Medio | Confini vincolanti §13.5, stesso dominio via Caddy, niente logica in Next, OpenAPI + codegen + drift check, Compose unico; in M0 valutare l'attrito reale ed eventualmente ridurre a un solo runtime con ADR |
| Deriva contratto API o auth duplicata | Medio | Django unico proprietario di auth/dominio; `django-allauth` unico flusso di login; client generato; drift check in CI; test E2E login/CSRF; code review sui confini |
| Bypass della MFA tramite login nativo di Django Admin | Alto | `/admin/login/` disabilitato o rediretto a `allauth`; custom `AdminSite.has_permission`/middleware richiede sessione `allauth` + MFA verificata; test T30; audit accessi admin |
| Ruoli/permessi duplicati e incoerenti | Medio | Auth nativa Django come unica fonte (`Group`, `Permission`, `is_staff`, `is_superuser`); nessuna colonna `role`; service con audit per modifiche privilegiate; test T15 |
| Cursore di paginazione manomesso | Medio | Firma HMAC verificata prima del decode, schema e filtri validati, 400 `INVALID_CURSOR`, valori solo parametri tipizzati, test T32 |
| Dipendenza da punteggi/layout dei provider | Alto | Adapter e mapping ID interni; niente score artificiale; matrice dati per campo |
| Esposizione voti privati tramite API o rendering Next | Alto | Autorizzazione a livello risorsa in Django, test di isolamento anche su HTML/RSC/cache SSR, `no-store`, payload minimi |
| Perdita database o migrazione fallita | Alto | Backup cifrati con chiave separata, restore provati, strategia expand/contract, transazioni, release con recovery |
| Esposizione del server a Internet | Alto | Caddy HTTPS o VPN, aggiornamenti, segreti, rate limit, MFA obbligatoria per Super Admin e accesso Django Admin, scan dipendenze/immagini |
| Duplicati quando cambia provider | Medio | Identificativi canonici, matching verificato, mapping manuale; record manuali con `origin=MANUAL` associati solo tramite mapping curato |
| Ranking distorti da campioni piccoli | Medio | Conteggi, soglie, media semplice esplicita; bayesiano solo in seguito se necessario |
| Overengineering e scope creep oltre la v0.1 | Medio | Tabella "subito/rimandato" §2, versioni v0.1–v1.0, DoD v0.1, criterio d'uso §20.5; funzionalità rimandate disabilitate |
| Metadati incompleti (durata, episodi) | Medio | Campi nullabili, no stime spacciate per fatti |
| Poco spazio/RAM su NAS/VPS (build Next, due runtime) | Medio | Metriche, limiti, backup, build in CI o fuori dall'host, sizing verificato |

## 23. Riferimenti

- [AniList API — Terms of Use](https://docs.anilist.co/guide/terms-of-use) — restrizioni per tracker concorrenti, raccolta e memorizzazione; consultato il 18/12/2026.
- [AniList API — Introduction](https://docs.anilist.co/guide/introduction) — documentazione introduttiva della fonte; consultato il 18/12/2026.
- [TMDB API — FAQ](https://developer.themoviedb.org/docs/faq) — uso non commerciale e attribuzione; consultato il 18/12/2026.
- [Kitsu — JSON:API Documentation](https://hummingbird-me.github.io/api-docs/) — documentazione tecnica; non implica autorizzazione generalizzata al riutilizzo dei dati; consultato il 18/12/2026.
- [MyAnimeList API ufficiale](https://myanimelist.net/apiconfig/references/api/v2) — candidato da verificare con i relativi termini d'uso.
- [Jikan](https://jikan.moe/) — interfaccia non ufficiale, da non usare per aggirare i limiti dell'API ufficiale; candidato da verificare prima di un'integrazione.
- [Django](https://docs.djangoproject.com/), [Django Ninja](https://django-ninja.dev/), [django-allauth](https://docs.allauth.org/), [django-axes](https://django-axes.readthedocs.io/), [Next.js](https://nextjs.org/docs), [Tailwind CSS](https://tailwindcss.com/docs), [shadcn/ui](https://ui.shadcn.com/), [openapi-typescript](https://openapi-ts.dev/), [PostgreSQL](https://www.postgresql.org/docs/), [Caddy](https://caddyserver.com/docs/), [Docker Compose](https://docs.docker.com/compose/), [pytest](https://docs.pytest.org/), [Playwright](https://playwright.dev/) — riferimenti per l'implementazione, da consultare per versioni correnti e compatibilità effettive.
- [OWASP ASVS](https://owasp.org/www-project-application-security-verification-standard/) — riferimento per verifica della sicurezza applicativa in fase di implementazione.

---

## Prossimo passo pratico

1. Scrivere gli ADR di M0: ADR-001 architettura e stack definitivo (Next.js + TypeScript/Tailwind/shadcn; Django + Django Ninja REST; Django + `django-allauth`; PostgreSQL; Caddy; Compose; monorepo Git) con confini §13.5; ADR auth/sessioni (verifica della modalità headless/API di `django-allauth`, MFA obbligatoria anche per Django Admin, logout corrente vs logout-all); ADR ruoli nativi Django; ADR cursore firmato; ADR rate limiting. **Avviare contestualmente il gate provider** con candidati, matrice dati, responsabile e data di decisione.
2. Creare lo scheletro del monorepo come in §13.3: backend Django (utente custom prima della prima migrazione), frontend Next.js, Caddy, PostgreSQL in Compose, schema OpenAPI + client TS generato e CI minima (lint, test, drift check).
3. Eseguire i due spike timeboxati di M0: (a) login → sessione → CSRF → MFA → logout corrente/logout-all/sospensione end-to-end da Next a Django, inclusa la verifica che `/admin/` non sia raggiungibile senza MFA; (b) ranking personale con filtri, tie-break, cursore firmato e rifiuto di cursori manomessi. Niente tuning `EXPLAIN` in questa fase. Se il doppio runtime mostra attrito eccessivo, decidere con ADR entro M0.
4. Implementare schema v0.1, `bootstrap_admin`, permessi nativi Django e test di isolamento, CSRF e concorrenza; integrare il provider autorizzato (o, in attesa del gate, il fallback manuale + `FakeProvider`) e il form rapido di aggiunta anime mancante per il proprietario; convalidare il flusso completo Esplora → Watchlist → Visione → Completato → Voto → Ranking generale/per genere.
5. Completare dashboard, Django Admin minimo (MFA obbligatoria), export JSON, backup cifrato con chiave separata, prova di restore e QA (E2E, axe, 360 px); distribuire in modalità privata e usare l'app per 2–4 settimane secondo §20.5.
6. Dopo la v0.1, procedere per versioni (v0.2 valutazioni/tag; v0.3 ranking manuali e statistiche; v0.4 inviti/amicizie/privacy; v0.5 community e confronto amici; v1.0 stabilizzazione) solo in base all'uso reale. Se il gate provider non è ancora superato, trattarlo come rischio aperto da chiudere, non come funzionalità completata; non introdurre worker dedicati, ranking bayesiano o ottimizzazioni avanzate prima che servano.

**Risultato atteso:** un'app personale funzionante e controllabile (AnimeRank v0.1 — Tracker personale), con backend Django proprietario di dominio, auth e admin, UI Next.js rapida e accessibile, ricerca e schede da provider autorizzato (o fallback manuale rapido), ranking personale ed esterno, una base multiutente e permessi già corretti, progettata per crescere per versioni fino a diventare un tracker condiviso tra amici.
