# AnimeRank — Piano di progetto e specifica funzionale

> **Nome provvisorio:** AnimeRank  
> **Versione del documento:** 1.0 — 18 dicembre 2026  
> **Stato:** proposta per lo sviluppo, non applicazione già implementata  
> **Destinazione:** web app responsive, inizialmente privata, predisposta per più utenti e self-hosting.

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
- Assegnare un voto personale a ogni anime e confrontarlo con la valutazione della community esterna.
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
5. **Semplicità:** niente microservizi, feed social, chat o sistemi di machine learning nell'MVP.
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

Legenda: **P0** = requisito MVP; **P1** = ampliamento personale; **P2** = condivisione; **P3** = funzionalità evolute.

| Funzionalità | Priorità | Note |
|---|---|---|
| Account, login e logout | P0 | Primo account Super Admin; registrazione chiusa |
| Catalogo e ricerca anime | P0 | Provider autorizzato o catalogo manuale di prova |
| Scheda anime | P0 | Copertina, informazioni, voti, stato personale |
| Watchlist, in visione, completati, in pausa, abbandonati | P0 | Stati mutuamente esclusivi |
| Progresso episodi | P0 | Aggiornamento rapido e persistente |
| Voto personale decimale | P0 | Facoltativo, scala 1–10 |
| Voto della community esterna | P0* | Vincolato alla disponibilità e ai permessi del provider |
| Ranking personale e community esterna | P0* | Generi, formati, anni, stati |
| Preferiti e note personali | P0 | Indipendenti dallo stato di visione |
| Dashboard essenziale | P0 | Liste, riepilogo, scorciatoie |
| Backup e export dei dati propri | P0 | Da non rimandare alla fase social |
| Pannello Super Admin minimo | P0 | Utenti, configurazione, salute del sistema |
| Tag personali e valutazioni secondarie | P1 | Privacy e gestione spoiler |
| Ranking manuale e salvataggio filtri | P1 | Separati dal voto numerico |
| Statistiche avanzate | P1 | Analisi dei gusti, confronti |
| Importazione liste esterne | P1 | Anteprima, associazione, deduplicazione |
| Inviti, profili e amicizie | P2 | Registrazione pubblica non necessaria |
| Voti e ranking degli amici | P2 | Solo dati autorizzati |
| Community interna aggregata | P2 | Consenso e soglia anti-identificazione |
| Liste condivise e consigli | P3 | Collaborazione |
| Raccomandazioni personalizzate | P3 | Prima formule semplici, poi optional avanzati |

\* In assenza di una fonte autorizzata, l'app permette comunque il tracking e il ranking personale. Non mostra punteggi esterni inventati, né presenta dati fittizi come reali. Completare l'integrazione con una fonte lecita resta un requisito per dichiarare conclusa l'intera feature P0.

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
2. Eseguire un comando locale di bootstrap per creare il proprietario o associargli un'identità.
3. Non distribuire credenziali predefinite, né esporre un wizard pubblico che permetta a un visitatore di diventare amministratore.
4. Bloccare la rimozione o retrocessione dell'ultimo Super Admin attivo, incluse richieste concorrenti.
5. In modalità privata il sito richiede il login anche per Esplora e le API non pubbliche.

### 3.4 Gestione dell'account

Username unico (normalizzato), nome visualizzato, avatar opzionale, preferenza lingua, timezone, privacy e ruolo. L'email non viene mai mostrata a visitatori. Stati: attivo, sospeso, in eliminazione. Una sospensione revoca le sessioni; la riattivazione non riutilizza le vecchie sessioni. Prevedere recupero accesso e cambio credenziali coerenti con il sistema di autenticazione scelto.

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
| Admin | /admin | Controllo di piattaforma |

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

### 12.1 Pannello Super Admin (P0)

- Dashboard: numero account attivi/sospesi, numero titoli del catalogo locale, ultimi errori di integrazione, stato DB e backup.
- Utenti: ricerca, stato, ruolo, sospensione/riattivazione, revoca sessioni; azioni rischiose con conferma e audit.
- Configurazione: modalità registrazione, provider attivo, opzioni compatibili con le condizioni d'uso, feature flag.
- Catalogo locale: correzione associazioni e duplicati, gestione record manuali non attribuiti a un provider, invalidazione cache consentita.
- Audit: actor, azione, risorsa, esito, timestamp; non includere segreti o note personali.
- Backup: stato ultimo backup e documentazione del ripristino; strumenti di restore gestiti fuori dall'endpoint web.

P2: gestione inviti, moderazione di contenuti pubblici, report di abuso, eventuali notifiche.

Il pannello non è un lettore indiscriminato dei dati personali. Operazioni tecniche di DB e backup restano riservate agli operatori del server e protette separatamente dalle sessioni web.

## 13. Architettura tecnica

### 13.1 Stack proposto (da confermare in fase di avvio)

| Livello | Scelta | Motivazione |
|---|---|---|
| Frontend / server applicativo | Next.js, TypeScript, App Router | Un solo progetto full-stack |
| UI | Tailwind CSS + componenti shadcn/ui personalizzati | Interfaccia originale, coerenza e accessibilità |
| Database | PostgreSQL | Relazioni, vincoli e aggregazioni |
| ORM / migrazioni | Prisma | Schema tipizzato e migrazioni versionate |
| Autenticazione | Auth.js con metodo compatibile da definire | Gestione sessioni, eventuale OIDC |
| Validazione input | Zod o equivalente | Validazione condivisa, enforcement sul server |
| Test | Vitest + Playwright, integration test con PostgreSQL | Test unitari, integrazione ed E2E |
| Runtime | Versione Node.js LTS compatibile | Stabilità e portabilità |
| Deployment | Docker Compose, reverse proxy HTTPS | Self-hosting riproducibile |

Verificare prima di installare le versioni correnti e compatibilità di runtime, framework, auth, ORM e adapter. Non assumere che una particolare modalità di sessione o gestione credenziali sia supportata da una versione senza leggere la documentazione.

### 13.2 Architettura logica

```mermaid
flowchart TD
    B[Browser desktop / mobile] --> R[Reverse proxy HTTPS]
    R --> A[Next.js app + API interne]
    A --> G[Autenticazione e autorizzazione]
    A --> T[Tracking, ranking, admin]
    G --> DB[(PostgreSQL)]
    T --> DB
    T --> P[Adapter provider catalogo]
    P --> E[API esterna autorizzata]
    P --> C[Cache ammessa dal provider]
    C --> DB
    DB --> K[Backup cifrati]
```

- Browser non chiama direttamente API del catalogo se sono necessari segreti.
- Route handler e server actions accedono alla stessa logica di autorizzazione e di dominio.
- Monolite modulare: nessun microservizio. Aggiungere worker/job scheduler solo quando aggiornamenti, import o ranking aggregati diventano costosi.
- Identificativi interni indipendenti dai provider; provider sostituibile senza migrare voti o liste.

### 13.3 Struttura repository proposta

```text
anime-rank/
  src/
    app/
      (auth)/
      (app)/
      admin/
      api/v1/
    components/
      anime/
      tracking/
      rankings/
      ui/
    features/
      auth/
      catalog/
      library/
      ratings/
      rankings/
      statistics/
      social/
      admin/
    server/
      auth/
      authorization/
      providers/
      repositories/
      services/
      validation/
    lib/
  prisma/
    schema.prisma
    migrations/
  tests/
    unit/
    integration/
    e2e/
  scripts/
    bootstrap-admin/
    backup/
  docs/
  Dockerfile
  compose.yaml
  .env.example
  README.md
```

### 13.4 Gestione stato e caching

URL query params per filtri condivisibili (esclusi valori sensibili), stato locale UI per interazioni, dati persistenti sul DB. Eseguire modifiche ottimistiche solo con annullamento su errore e invalidazione della vista. Query personalizzate non devono essere salvate in cache condivise senza chiavi e regole di isolamento corrette; preferire no-store per dati privati.

## 14. Provider dei dati

### 14.1 Decisione da prendere prima del collegamento a fonti reali

Nella discussione iniziale era stata proposta AniList. La documentazione ufficiale [AniList: Terms of Use](https://docs.anilist.co/guide/terms-of-use), consultata il 18/12/2026, contiene però restrizioni sull'uso della sua API in tracker concorrenti non complementari, sull'archiviazione tramite API e sulla raccolta massiva di dati. **Il progetto non deve assumere che l'uso personale o gratuito renda automaticamente consentita questa integrazione.**

Prima di usare AniList per un tracker indipendente, verificare l'applicabilità delle condizioni e ottenere chiarimenti o autorizzazione quando necessaria. Non aggirare le restrizioni usando scraping, mirror o proxy. Non importare massivamente catalogo, sinossi, immagini o punteggi senza diritti adeguati.

### 14.2 Candidati

| Fonte | Interesse | Verifiche necessarie |
|---|---|---|
| AniList | Ricchezza di generi, tag e ranking | Compatibilità tracker, autorizzazione, caching, dati e immagini |
| TMDB | Film e serie TV, immagini e voti; candidato non specialistico | Copertura anime, attribuzione, condizioni API e immagini, caching e filtri |
| Kitsu | API catalogo anime | Condizioni d'uso dati, copertura, affidabilità e granularità dei filtri |
| Jikan / servizi MAL | Possibile copertura anime | Jikan è un'interfaccia non ufficiale; accessibilità tecnica non implica permesso di riuso dei dati sottostanti |
| Catalogo proprio/manuale | Nessuna dipendenza tecnica; adatto a test e fallback | Inserire solo metadati e risorse utilizzabili legittimamente; non offre voti esterni di default |

TMDB è un candidato da valutare per uso personale non commerciale: la sua [FAQ API](https://developer.themoviedb.org/docs/faq) descrive accesso non commerciale con attribuzione; questo non sostituisce la verifica dei termini completi e delle condizioni per i singoli dati. Kitsu dispone di [documentazione API](https://hummingbird-me.github.io/api-docs/); la licenza del codice/documentazione non è di per sé una licenza sul catalogo o sulle copertine.

### 14.3 Adapter

Contratto interno indicativo:

```ts
interface AnimeProvider {
  name: string;
  capabilities: ProviderCapabilities;
  search(query: SearchQuery): Promise<SearchPage>;
  getAnime(externalId: string): Promise<ProviderAnime>;
  getRanking?(filters: RankingFilters): Promise<RankingPage>;
}
```

ProviderCapabilities specifica supporto ricerca, generi, punteggi, conteggi voti, stagioni, ranking globale, immagini e permessi di memorizzazione. Il DTO normalizzato contiene campi facoltativi per informazioni non disponibili; aggiungere metadati di provenienza, aggiornamento e scala del rating.

### 14.4 Integrazione e caching

- Leggere le policy applicabili prima di determinare dati persistibili, TTL, attribution e immagini.
- Nessuna sincronizzazione dell'intero catalogo per default; richieste on-demand per ricerca, dettagli e ranking autorizzati.
- Persistenza delle informazioni proprie dell'utente, degli ID esterni e dei metadati solo nella misura consentita dal provider.
- Richieste con timeout, limite di concorrenza, backoff con jitter su errori temporanei e rispetto dei limiti dichiarati, incluso Retry-After quando disponibile.
- Evitare retry su errori di autenticazione o richieste invalide.
- Se la policy consente cache: chiavi contenenti provider/query, scadenze configurabili; conservare solo campi ammessi. Se un dato scade, gestirne aggiornamento o rimozione secondo la policy.
- Provider indisponibile: mantenere liste e voti personali, mostrare campi esterni mancanti o obsoleti solo se legittimamente disponibili.
- Non fondere schede di fonti diverse per solo titolo: usare mapping curati e identificatori stabili; preferire controllo umano nei casi ambigui.
- Test con adapter fittizio e fixture create per il progetto, non con interi dump non autorizzati.

### 14.5 Gate di accettazione provider

Per essere attivato in produzione, documentare i termini, l'attribuzione, i diritti d'uso delle immagini e dei metadati, la copertura dei ranking e dei filtri, le regole di cache e la gestione delle quote. Se non c'è una fonte idonea, lasciare il provider esterno disabilitato; non simulare la community reale.

## 15. Modello dati

Schema concettuale PostgreSQL/Prisma, con nomi indicativi in inglese. PK = chiave primaria; FK = chiave esterna; UQ = univoco. I timestamp tecnici usano timestamptz/UTC; date personali prive di orario usano DATE.

### 15.1 Entità principali — MVP

| Tabella | Campi essenziali | Vincoli e note |
|---|---|---|
| users | id PK, username, email, display_name, avatar_url, role, status, locale, timezone, created_at, updated_at | username normalizzato UQ; email normalizzata UQ se richiesta dal metodo auth |
| auth_accounts / sessions | Campi secondo adapter scelto | Identità e sessioni conforme all'auth; se presenti segreti, storage protetto |
| privacy_settings | user_id PK/FK, profile_visibility, ratings_visibility, list_visibility, watchlist_visibility, stats_visibility, reviews_visibility, rankings_visibility, contribute_to_community | Default PRIVATE e contributo false |
| anime | id PK, title_display, title_original?, synopsis?, cover_url?, format?, release_status?, start_date?, end_date?, episode_count?, duration_minutes?, adult_content?, created_at, updated_at | Identità interna; metadati persistiti solo se autorizzati, campi opzionali |
| anime_external_refs | id PK, anime_id FK, provider, external_id, source_url?, fetched_at?, expires_at? | UQ(provider, external_id); eventuale mapping multiplo |
| external_ratings | id PK, anime_external_ref_id FK, raw_score?, raw_scale_min?, raw_scale_max?, normalized_score?, vote_count?, popularity?, fetched_at, expires_at? | Ultimo snapshot consentito, UQ(reference); dati mancanti null |
| genres | id PK, slug, display_name | UQ(slug) |
| anime_genres | anime_id FK, genre_id FK | PK composta; associazione solo dove autorizzata |
| user_anime | id PK, user_id FK, anime_id FK, status, progress, score_tenths?, favorite, priority, started_on?, completed_on?, private_note?, version, created_at, updated_at | UQ(user_id, anime_id); score 10..100 o null; progress >= 0 |
| user_activity | id PK, user_id FK, anime_id FK opzionale, event_type, payload_minimal, created_at | Eventi minimi per statistiche; niente segreti |
| app_settings | id PK, registration_mode, provider_name, feature_flags, updated_at, updated_by FK | Singleton o config tipizzata |
| audit_logs | id PK, actor_user_id?, action, target_type, target_id?, outcome, request_id?, created_at | Traccia azioni privilegiate, senza dati sensibili |
| idempotency_keys | user_id FK, action_key, request_hash, response_metadata, expires_at | UQ(user_id, action_key); scadenza per azioni con retry |

Il campo anime.title_display rappresenta il titolo lecitamente persistibile necessario al tracker, ad esempio inserito dall'utente o disponibile da un provider autorizzato al salvataggio. Se i termini non permettono di salvare certi campi, recuperarli soltanto quando consentito e non metterli nel DB; il fallback manuale dev'essere indipendente.

Anime personali aggiunti manualmente: mantenere un catalogo di record manuali creati e curati dall'admin nella prima versione. Gli utenti ordinari, in futuro, possono proporre aggiunte senza modificare direttamente il catalogo comune. Un eventuale catalogo manuale privato richiede un campo owner e controlli dedicati.

### 15.2 Entità aggiuntive — P1

| Tabella | Campi essenziali | Vincoli e note |
|---|---|---|
| rating_criteria | id, key, label, active | UQ(key); criterio di sistema |
| user_anime_ratings | user_anime_id FK, criterion_id FK, score_tenths | PK composta; score 10..100 |
| personal_tags | id, user_id FK, name, normalized_name, color?, spoiler | UQ(user_id, normalized_name) |
| user_anime_tags | user_anime_id FK, personal_tag_id FK | PK composta; appartenenza allo stesso owner obbligatoria |
| reviews | id, user_anime_id FK, body, spoiler, visibility, created_at, updated_at | UQ(user_anime_id) se una recensione per anime |
| collections | id, user_id FK, name, description?, kind, filter_config?, visibility, version, timestamps | kind = DYNAMIC o MANUAL; schema filtri validato e versionato |
| collection_items | collection_id FK, anime_id FK, position | UQ(collection_id, anime_id), UQ(collection_id, position) |
| import_jobs | id, user_id FK, status, mapping_config, counts, errors?, created_at | Preview/commit distinti; retention file temporanei |
| watch_cycles | id, user_anime_id FK, cycle_number, progress, started_on?, completed_on? | Rewatch opzionale; UQ(user_anime_id, cycle_number) |

Se si aggiungono watch_cycles, migrare il progresso iniziale nel primo ciclo senza perdere storia, e ridefinire esplicitamente le metriche sugli episodi complessivi.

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

### 15.5 Indici e integrità

- user_anime(user_id, status, updated_at)
- user_anime(user_id, score_tenths DESC)
- user_anime(anime_id, score_tenths) per aggregati autorizzati
- anime_genres(genre_id, anime_id)
- anime_external_refs(provider, external_id) unico
- anime(format, start_date) se le query reali lo richiedono
- user_activity(user_id, created_at)
- friendships(user_low, status) e friendships(user_high, status)
- audit_logs(created_at) e audit_logs(actor_user_id, created_at)

Vincoli database dove possibili; regole cross-table (es. stesso owner di tag e lista) applicate transazionalmente o mediante FK composte adatte. Preferire ID auto-generati lato server; UUID/CUID da scegliere. Usare transazioni per bootstrap, accettazione inviti, aggiornamento ranghi manuali, modifica progresso e azioni amministrative sensibili.

Politica di cancellazione: cancellare o anonimizzare i dati personali correlati secondo flussi documentati; preservare il catalogo condiviso, rimuovere i contributi aggregati, non lasciare riferimenti orfani. L'audit può conservare solo informazioni minime necessarie, con retention definita; non cancellare l'ultimo Super Admin senza procedura di successione.

## 16. API interne e contratti

API indicativa JSON sotto /api/v1. In alternativa alcuni endpoint possono essere server actions, mantenendo logica di dominio, validazione e autorizzazione comuni. I percorsi non indicano implementazione già esistente.

| Metodo e percorso | Funzione | Accesso |
|---|---|---|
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
| GET /me/export | Export JSON/CSV propri dati | Login, owner |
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

Definire enumerazioni, filtri ammissibili, casi di incompatibilità (es. source=manual senza collectionId), limite massimo pagina (proposto 50), cursori stabili per sort e ID. Se la fonte non supporta ricerche globali con quei filtri, dichiarare ambito e limitazioni; non usare un sottoinsieme per eguagliare l'intero ranking.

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
- Verifica esistenza dell'anime e regole di progresso.
- Converte score nel formato interno.
- Verifica versione, aggiorna atomicamente e restituisce record normalizzato.
- Rifiuta campi non consentiti, ad esempio role o userId.

Errori: 400 input invalido, 401 non autenticato, 403 non autorizzato o 404 per risorsa privata da non rivelare, 409 conflitto/versione obsoleta, 429 limiti, 502/503 provider indisponibile. Restituire codice stabile, messaggio utile e requestId, senza stack trace e dati interni.

## 17. Sicurezza, affidabilità e privacy tecnica

### 17.1 Checklist di sicurezza

- [ ] Autenticazione mediante libreria mantenuta, metodo definito prima dell'implementazione (OIDC/identity provider o credenziali locali gestite in sicurezza).
- [ ] Se si usano password locali, hashing moderno con libreria appropriata, policy ragionevole, recupero sicuro e nessuna password in chiaro; non implementare crittografia artigianale.
- [ ] Sessioni revocabili, cookie con attributi Secure in HTTPS, HttpOnly e SameSite appropriato.
- [ ] Protezione CSRF per operazioni cookie-auth, secondo framework e flusso auth.
- [ ] Password/reset/inviti protetti con rate limiting, scadenze e token non memorizzati in chiaro quando applicabile.
- [ ] MFA per Super Admin consigliato se supportato dal metodo di autenticazione; in fase di apertura al pubblico rivalutare i requisiti.
- [ ] Autorizzazione server-side default deny, role check e object-level access control.
- [ ] Verifica dei parametri con schema; query parametrizzate; limiti su payload, file e paginazione.
- [ ] Rendering sicuro del testo utente, XSS test, CSP/headers adeguati, no HTML non fidato.
- [ ] Successione dei ruoli senza perdere ultimo Super Admin, protezione contro privilege escalation.
- [ ] Evitare inviti aperti e account enumeration.
- [ ] Se il server recupera immagini/URL esterni: host autorizzati, blocco reti interne, redirect e limiti di dimensione controllati per prevenire SSRF.
- [ ] Segreti solo lato server, credenziali per ambienti distinti, niente dati privati nei log.
- [ ] Dipendenze aggiornate e scansione vulnerabilità prima del deployment.
- [ ] Logout, sospensione e cambio permessi invalidano le autorizzazioni obsolete lato server.

### 17.2 Principi privacy tecnica

- Le risorse appartengono all'account, non al browser o a un ID fornito dal client.
- Evitare telemetria di terze parti nell'MVP; logging minimo per salute e sicurezza.
- Esportazione self-service e procedura di cancellazione account; rimuovere i dati anche dagli aggregati e dai contenuti condivisi dove applicabile.
- Dati personali assenti dalle risposte delle pagine pubbliche e dai dati serializzati non necessari al client.
- Non cache condivisa per voti personali, profili privati, note o amicizie.
- Definire un'informativa e retention comprensibili prima di invitare utenti esterni. Per apertura pubblica, riesaminare obblighi privacy, gestione richieste utenti e policy di moderazione con competenza adeguata; il documento non certifica conformità normativa.

### 17.3 Qualità del servizio (target iniziali, da misurare)

- Funzioni locali (liste, voti, ranking del proprio catalogo): obiettivo risposta backend p95 < 500 ms in condizioni normali, senza dipendenze esterne.
- Ricerca: mostrare feedback di caricamento subito; obiettivo < 2 s se il provider risponde normalmente.
- UI utilizzabile a 360 px di larghezza senza overflow importante.
- Concorrenza iniziale: circa 1–20 utenti attivi, da verificare su hardware reale.
- In caso di timeout esterno, restano utilizzabili almeno tracker e dati personali già presenti.
- Nessun requisito di alta disponibilità/failover automatico per MVP privato.
- Stato health con informazioni minime, metriche essenziali e log strutturati con rotazione.
- Le soglie sono obiettivi proposti, non prestazioni misurate.

## 18. Deployment, backup e manutenzione

### 18.1 Opzione consigliata

Self-hosting via Docker Compose su VPS, mini-PC o NAS compatibile; alternativa cloud gestita se si preferisce ridurre l'amministrazione manuale. Un VPS pubblico richiede hardening e aggiornamenti; per accesso esclusivamente personale è possibile usare una VPN privata invece di esporre il servizio direttamente a Internet.

```text
Browser
  -> HTTPS / VPN
     -> Reverse proxy (Caddy, Nginx o equivalente)
        -> app Next.js
           -> PostgreSQL su rete interna
           -> provider esterno autorizzato, se configurato
```

Container proposti: app, db, proxy (opzionale se già esistente); eventuale processo separato per scheduling/backup. Solo il proxy è esposto pubblicamente, il database non pubblica la porta su Internet. Volume persistente per PostgreSQL, gestione segreti e backup al di fuori dell'immagine. Non dipendere dal filesystem effimero del container applicativo.

### 18.2 Variabili d'ambiente (nomi interni indicativi)

```dotenv
DATABASE_URL=
APP_BASE_URL=
AUTH_SECRET=
CATALOG_PROVIDER=manual
CATALOG_API_KEY=
REGISTRATION_MODE=private
LOG_LEVEL=info
```

Adattare i nomi alle versioni effettive del framework e dell'auth. Distribuire solo .env.example senza valori sensibili. ADMIN bootstrap con comando dedicato; non lasciare segreti di amministrazione persistenti dove non necessari. Non esporre segreti tramite variabili pubbliche del frontend.

### 18.3 Pipeline rilascio

1. Build dell'immagine con dipendenze e lockfile verificati.
2. Lint, typecheck, unit test e test integrazione.
3. Build applicativa e smoke test su staging/database di test.
4. Backup prima delle migrazioni importanti.
5. Applicazione migrazioni da processo unico, fail-fast.
6. Avvio della nuova immagine e health check.
7. Test login, lista, modifica voto e ranking.
8. Rollback dell'immagine solo se schema compatibile; per migrazioni incompatibili usare procedura di recovery collaudata.

### 18.4 Backup proposti

- Dump consistente PostgreSQL giornaliero e prima di aggiornamenti/migrazioni.
- Conservazione iniziale suggerita: 7 giornalieri e 4 settimanali, da adattare a capacità e privacy.
- Cifratura dei backup e copia off-site protetta, accessibile solo agli operatori necessari.
- Verifica dell'ultimo backup nel pannello admin senza esporre il contenuto.
- Ripristino periodico su un database isolato con controllo numero utenti, liste, voti e integrità delle FK.
- Backup dei dati propri distinto dalla cache provider; rispettare le condizioni di conservazione dei dati esterni.
- Definire selettività, retention e rimozione dei dati da backup nel ciclo di conservazione; non promettere cancellazione immediata da snapshot immutabili.
- Obiettivo RPO (perdita massima di dati) 24 h e RTO (tempo di recupero) 2–4 h, da verificare con prova pratica; non garantiti.

Dimensionamento iniziale orientativo: 1–2 vCPU e 2–4 GB RAM per pochi utenti, verificando uso reale di app, PostgreSQL, build e proxy. Non è un preventivo, né una garanzia di prestazioni. Costi di hosting, dominio, backup remoto e eventuale licenza provider dipendono dalle scelte effettive.

## 19. Importazione ed esportazione

### 19.1 Export (P0)

JSON versionato come formato completo e CSV come formato leggibile. Includere ID interni ed eventuali riferimenti esterni consentiti, dati propri di tracking, voto, stato, date, progressi, preferiti, note, tag e ranking quando disponibili. Non includere credenziali, token, dati altrui o catalogo esterno non esportabile.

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

CSV in UTF-8, gestione quoting e neutralizzazione di formule spreadsheet in campi testuali non fidati. L'export non sostituisce il backup server, ma garantisce portabilità.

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

La sequenza è proposta, non stima garantita. Per uno sviluppatore individuale, durata indicativa in giornate di lavoro effettivo, escluse attese autorizzazioni provider e iterazioni di design.

| Milestone | Indicazione | Deliverable |
|---|---:|---|
| M0 — Fondamenta e decisioni | 2–4 gg | Repo, provider gate, stack, schema iniziale, wireframe |
| M1 — Accesso e dati | 3–5 gg | DB, migrazioni, primo Super Admin, login, autorizzazioni |
| M2 — Catalogo | 3–6 gg | Adapter manuale/test, eventuale fonte autorizzata, ricerca, dettaglio |
| M3 — Tracker | 4–7 gg | Liste, stati, progresso, voti, note, preferiti |
| M4 — Ranking e dashboard | 4–7 gg | Ranking personal/esterno, filtri, sort, dashboard, statistiche base |
| M5 — Admin, export e rilascio | 4–8 gg | Admin base, export, Docker, backup, QA e deploy |
| MVP | 20–37 gg indicativi | P0 utilizzabile in modalità privata |
| M6 — Power user | Da stimare | Tag, criteri, ranking manuali, import e statistiche avanzate |
| M7 — Closed beta amici | Da stimare | Inviti, amicizie, privacy e aggregati |
| M8 — Community estesa | Da stimare | Moderazione, condivisione, suggerimenti, eventuale pubblico |

### 20.1 Backlog P0 (primo rilascio)

| ID | As a user / admin | Esito verificabile |
|---|---|---|
| CORE-01 | Come sviluppatore voglio un avvio ripetibile | Compose, .env.example, schema migrabile e README |
| AUTH-01 | Come proprietario voglio creare il mio account | Bootstrap produce un Super Admin senza credenziali predefinite |
| AUTH-02 | Voglio accedere in sicurezza | Login/logout, sessioni e route protette |
| AUTH-03 | Voglio predisporre più utenti | Ogni query delle liste filtra per owner; test con due account |
| CAT-01 | Voglio cercare gli anime | Risultati paginati da provider consentito o catalogo manuale |
| CAT-02 | Voglio aprire una scheda | Informazioni disponibili e azioni personali funzionanti |
| CAT-03 | Voglio vedere il voto esterno | Fonte, scala e timestamp corretti; fallback se manca |
| LIB-01 | Voglio creare la watchlist | Aggiunta senza duplicati, stato PLANNING |
| LIB-02 | Voglio aggiornare il progresso | +1 atomico, vincoli e visualizzazione |
| LIB-03 | Voglio mantenere i completati | Cambio stato, date, filtri |
| LIB-04 | Voglio dare un voto personale | Decimali salvati correttamente, voto indipendente |
| LIB-05 | Voglio aggiungere preferiti e note | Persistenza privata e aggiornamento |
| RANK-01 | Voglio ordinare i miei anime | Ordine e posizione corretti per voto |
| RANK-02 | Voglio filtrare i romance | Filtri genere, AND/OR, periodo, formato, stato |
| RANK-03 | Voglio confrontare con l'esterno | Ranking esterno con ambito veritiero e switch fonte |
| DASH-01 | Voglio riepilogo dell'attività | Conteggi reali e azioni rapide |
| ADMIN-01 | Voglio amministrare l'installazione | Pannello owner, utenti, ruoli e audit |
| OPS-01 | Voglio dati portabili | Export JSON e CSV |
| OPS-02 | Voglio proteggere il catalogo personale | Backup e prova ripristino documentati |
| QA-01 | Voglio usarla anche da smartphone | Test 360 px, tastiera e scenari di errore |

### 20.2 Backlog P1

TAG-01 tag personali; TAG-02 filtri tag/spoiler; RATE-01 valutazioni secondarie; REV-01 recensioni; RANK-04 ranking manuali; RANK-05 filtri salvati; RANK-06 differenza community e hidden gems; STAT-01 statistiche generi e attività; IMP-01 preview/commit import; UX-01 miglioramenti tema e rapidità; LIB-06 cronologia/rewatch se prioritario.

### 20.3 Backlog P2/P3

SOC-01 inviti e modalità registrazione; SOC-02 profilo e privacy; SOC-03 amicizia/blocco; SOC-04 voti amici; SOC-05 ranking amici; SOC-06 community interna e soglie; SOC-07 moderazione, notifiche e sospensione; SOC-08 confronto e compatibilità; SOC-09 liste condivise; DISC-01 raccomandazioni; PUB-01 revisione sicurezza e privacy, solo per eventuale apertura pubblica.

### 20.4 Regola di rilascio

Non attivare funzionalità social soltanto perché le tabelle esistono. Tutte le nuove feature sono disabilitate per default fino al superamento dei relativi test di autorizzazione e privacy. Non espandere il ranking esterno prima di avere confermato le condizioni del provider.

## 21. Test e criteri di accettazione

### 21.1 Strategia

- Unit test per conversione dei punteggi, filtri, spareggi, stati, differenze e formule.
- Test di integrazione su vero PostgreSQL di test per transazioni, foreign key, ownership e query.
- E2E browser per login, aggiunta, progresso, rating, ranking, export, admin e schermate mobile.
- Provider mock deterministico per evitare dipendenza da rete e dati reali.
- Eseguire lint, typecheck, test e build in CI su ogni modifica.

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
| T10 | Cambio ranking da personale a esterno | Cambia fonte/ordine senza modificare voti personali |
| T11 | Punteggio mancante | Testo non disponibile, non 0; escluso dal ranking pertinente |
| T12 | Parità punteggio e cambio pagina | Ordine deterministico e posizione coerente |
| T13 | Provider offline / dati scaduti | Liste e voti propri disponibili; fallback chiaro |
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
| T25 | Mobile 360 px e navigazione tastiera | Funzioni principali utilizzabili, senza clipping |

### 21.3 Test di isolamento dati

Creare almeno tre utenti A, B, C oltre al Super Admin. A e B possono avere lo stesso anime nel catalogo ma voti differenti. C non è amico di nessuno. Verificare che:

- A non possa leggere o modificare la scheda user_anime di B manipolando ID e payload.
- I ranking personali di A e B differiscano correttamente.
- Il Super Admin non ottenga voti privati nel pannello con le API normali.
- I dati privati non appaiano in paginazione, esportazioni, dashboard, cache, errori o proprietà JSON.
- In P2, B condivida il proprio voto solo agli amici autorizzati; C non deve ricavarlo da risultati o aggregazioni non consentite.
- L'eliminazione account o il blocco non lasci dati leggibili tramite vecchie sessioni e link.

### 21.4 Definition of Done MVP

- [ ] Installazione documentata, riproducibile e avvio senza account di default insicuri.
- [ ] Login/logout e autorizzazione verificati con più account.
- [ ] Catalogo utilizzabile; stato della decisione sul provider e delle autorizzazioni documentato.
- [ ] Watchlist, in visione, completati, pausa, abbandono, progresso, voti e note persistenti.
- [ ] Ranking personale e filtri corretti; ranking esterno completo se la fonte supportata è autorizzata, con limiti dichiarati.
- [ ] Dashboard e interfaccia responsive.
- [ ] Pannello Super Admin minimo, registro chiuso di default, audit essenziale.
- [ ] Export verificato, backup e restore provati.
- [ ] Test principali verdi; nessuna vulnerabilità critica nota non gestita.
- [ ] Nessun dato dimostrativo presentato come reale.
- [ ] Funzionalità social non terminate disabilitate.
- [ ] README di avvio, manutenzione, troubleshooting e recovery.

## 22. Decisioni aperte e rischi

Le seguenti scelte sono consigli tecnici o default di progetto; non erano state esplicitamente approvate dall'utente. Devono poter essere modificate prima del coding.

| Decisione | Default consigliato | Quando confermare |
|---|---|---|
| Nome e branding | AnimeRank, grafica originale dark viola | M0 |
| Hosting | Docker Compose, modalità privata, PostgreSQL | M0 |
| Fonte anime | Adapter indipendente, fonte attivata solo se autorizzata | M0–M2 |
| Login | Auth.js con provider/metodo scelto in base all'ambiente; per self-hosting opzione locale o OIDC sicura | M0–M1 |
| Ambito del ranking esterno | Catalogo coperto dalla fonte, se supportato | M2 |
| Voti | Scala 1–10, passo 0,1, principale indipendente | M1–M3 |
| Valutazioni secondarie | Facoltative, P1 | M6 |
| Ranking manuale | Collezioni distinte dai ranking automatici, P1 | M6 |
| Privacy | Tutto privato per default, pubblicazione opt-in | M1 e M7 |
| Soglia community | 5 contributori, score ponderato opzionale m=10 | M7 |
| Invitare amici | Modalità su invito, non pubblica | M7 |
| Rewatch | Un record corrente nell'MVP e cicli successivi | M6 |
| Titoli e lingua | UI italiana, titoli originali/inglesi, fallback disponibile | M0 |
| Import | Prima export proprietario, poi formati esterni ufficiali | M6 |

| Rischio | Impatto | Mitigazione |
|---|---|---|
| Fonte vieta un tracker indipendente | Alto | Gate legale/contrattuale; provider alternativo o manuale; niente scraping |
| Dipendenza da punteggi/layout dei provider | Alto | Adapter e mapping ID interni; niente score artificiale |
| Esposizione voti privati tramite API | Alto | Autorizzazione a livello risorse, test di isolamento, cache privata |
| Perdita database o migrazione fallita | Alto | Backup verificati, transazioni, release con recovery |
| Esposizione del server a Internet | Alto | Proxy HTTPS o VPN, aggiornamenti, segreti, rate limit, MFA dove possibile |
| Duplicati quando cambia provider | Medio | Identificativi canonici, matching verificato, mapping manuale |
| Ranking distorti da campioni piccoli | Medio | Conteggi, soglie, media e formula esplicita |
| Scope creep social | Medio | Feature flag, fasi, MVP personal-first |
| Metadati incompleti (durata, episodi) | Medio | Campi nullabili, no stime spacciate per fatti |
| Poco spazio sul NAS/VPS | Medio | Metriche, limiti, backup e sizing verificato |

## 23. Riferimenti

- [AniList API — Terms of Use](https://docs.anilist.co/guide/terms-of-use) — restrizioni per tracker concorrenti, raccolta e memorizzazione; consultato il 18/12/2026.
- [AniList API — Introduction](https://docs.anilist.co/guide/introduction) — documentazione introduttiva della fonte; consultato il 18/12/2026.
- [TMDB API — FAQ](https://developer.themoviedb.org/docs/faq) — uso non commerciale e attribuzione; consultato il 18/12/2026.
- [Kitsu — JSON:API Documentation](https://hummingbird-me.github.io/api-docs/) — documentazione tecnica; non implica autorizzazione generalizzata al riutilizzo dei dati; consultato il 18/12/2026.
- [Jikan](https://jikan.moe/) — candidato da verificare prima di un'integrazione.
- [Next.js](https://nextjs.org/docs), [Prisma](https://www.prisma.io/docs), [Auth.js](https://authjs.dev/), [PostgreSQL](https://www.postgresql.org/docs/), [Docker Compose](https://docs.docker.com/compose/) — riferimenti per implementazione, da consultare per compatibilità e configurazioni effettive.
- [OWASP ASVS](https://owasp.org/www-project-application-security-verification-standard/) — riferimento per verifica della sicurezza applicativa in fase di implementazione.

---

## Prossimo passo pratico

1. Confermare le decisioni M0: nome, hosting, autenticazione, scala voti e procedura di scelta della fonte catalogo.
2. Creare repository e ambiente locale Docker con PostgreSQL.
3. Implementare schema MVP, bootstrap Super Admin e test di isolamento.
4. Realizzare un adapter manuale con pochi anime dimostrativi chiaramente etichettati; convalidare l'intero flusso Esplora → Watchlist → Visione → Completato → Voto → Ranking Romance.
5. Integrare una fonte esterna solo dopo il gate di autorizzazione e verificare ranking e provenienza dei punteggi.
6. Completare dashboard, admin, export e test di ripristino.
7. Distribuire in modalità privata e usare l'app per un periodo prima di espandere le funzionalità.

**Risultato atteso:** un'app personale funzionante e controllabile, con una base multiutente e permessi già corretti, progettata per diventare gradualmente un tracker condiviso tra amici.
