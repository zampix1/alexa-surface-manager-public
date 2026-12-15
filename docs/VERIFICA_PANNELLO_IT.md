# Revisione del pannello prima della beta

**Aggiornamento del 15 dicembre 2026.** Le fasi 4–10 riportano prove con
dati sintetici. Le fasi 11–14H includono un collaudo su una seconda istanza
di Home Assistant. Il rilievo iniziale resta in fondo come riferimento.

## Fase 18A

Il pannello **Marketplace** di Home Assistant ha mostrato la revisione
installata, la beta disponibile e il pulsante **Aggiorna**. Dopo la
conferma nel dialogo e il riavvio, la pagina riportava ASM installato
e configurato. Controllati anche il menu delle versioni e l’inclusione
delle versioni preliminari. La [matrice](MATRICE_SERVIZI_14A_IT.md#fase-18a)
distingue questa prova dal primo download eseguito tramite WebSocket.

## Fase 15

Con Chrome a 1366 e 380 pixel abbiamo aperto tutte le nove viste senza
scorrimento orizzontale della pagina. Su ognuna delle due larghezze il
catalogo ha mostrato 61 schede per 59 servizi. Dei 54 pulsanti di scheda,
50 hanno inviato la richiesta simulata prevista. Gli altri quattro hanno
richiesto dati o una selezione preliminare per discovery, piano di regole,
luce composta e ripristino. Verificati anche cinque comandi rapidi.
Nessun invio ha richiesto una scrittura. Il controller interno della luce
composta completa il totale di 60 servizi.

Il wizard e la coda hanno superato le prove separate alle due larghezze,
inclusi dati incompleti, annullamento, conflitto dopo l’anteprima e lettura
parziale. Il [collaudo della beta](MATRICE_SERVIZI_14A_IT.md#beta-1)
distingue le simulazioni dalle letture autenticate.

## Fase 14H

### Trovare e distinguere gli omonimi

1. Apri **Risolvi → Gestisci un dispositivo Alexa → Aggiorna elenco**.
   Puoi scorrere 50 voci per volta o cercare in tutte le pagine insieme.
   La ricerca accetta nome, alias, produttore, stanza e ID dell’entità HA.
2. Seleziona **Solo nomi duplicati**. Il totale conta i dispositivi
   interessati. Un vecchio alias può spiegare perché due nomi visibili
   diversi compaiono fra i risultati. L’alias condiviso appare nella voce.
3. Confronta le entità e le stanze. Per distinguere due «Lampada da parete»
   puoi incollare l’ID completo di una delle due e rinominarla «Lampada
   parete nord». Una voce disabilitata richiede prima una correzione
   nell’app Alexa. La posizione in elenco non identifica il dispositivo.
4. Verifica l’identità nel riepilogo, controlla l’anteprima e conferma
   solo la modifica scelta. Dopo la rilettura cerca entrambi i nomi.
   ASM non accorpa né elimina automaticamente dispositivi.

**Stanze e gruppi.** Filtra la destinazione quando aggiungi o sposti un
dispositivo. Quando lo rimuovi, cerca la stanza di partenza. In **Rinomina
un gruppo Alexa** il filtro appare sopra i 50 gruppi. La ricerca scarta la
selezione quando questa esce dai risultati. Un gruppo omonimo resta
bloccato anche se il filtro nasconde le altre corrispondenze.

**Controlli.** Se la lettura si interrompe o cambia revisione, le
modifiche restano disabilitate. Riparti da **Aggiorna elenco** o
**Aggiorna gruppi**. Il riepilogo dei report conserva il limite di
250 righe per elenco. I moduli e le verifiche di coda caricano
l’inventario completo. La [matrice](MATRICE_SERVIZI_14A_IT.md#fase-14h)
distingue le prove sul catalogo sintetico da quelle su Alexa.

## Fase 14G

### Modificare un dispositivo dal pannello

Apri **Risolvi → Gestisci un dispositivo Alexa**. Usa **Aggiorna elenco**,
cerca per nome o stanza e scegli il dispositivo. Le operazioni disponibili
dipendono dalle sue assegnazioni. Una stanza già associata non può essere
scelta come nuova destinazione. In caso di nomi duplicati controlla anche
il produttore o l'entità. Una selezione ambigua blocca la preparazione.

Con **Prepara la modifica** il pannello genera la proposta e apre la coda.
Si può ancora annullare. Per uno spostamento servono entrambe le righe.
Una selezione incompleta o mista richiede di svuotare la coda e ricominciare.
Dopo **Anteprima coda** apri i controlli, scrivi `EXECUTE` e conferma la
lista. Il pannello aggiorna l'inventario e confronta l'identificativo e il
risultato atteso. In caso di dubbio usa **Torna ai dispositivi** e aggiorna
l'elenco prima di proporre altre modifiche.

**Verifica con Alexa.** In Chrome abbiamo caricato HTML e JavaScript
dell'installazione di prova e inoltrato le richieste alla sua API autenticata.
Con un dispositivo virtuale e due gruppi temporanei sono riusciti rinomina,
aggiunta, spostamento, rimozione e ripristino del nome. Verificati anche
annullamento, coda vuota e ricaricamento. Nessuna proposta scritta a mano.
La [matrice](MATRICE_SERVIZI_14A_IT.md#fase-14g) elenca i riscontri.

**Verifica simulata.** A 1366 e 380 pixel abbiamo ripetuto l'intero ciclo,
compresi un nome occupato dopo l'anteprima e una risposta di aggiunta
senza la nuova appartenenza. In quest'ultimo caso la coda ha conservato
la stanza iniziale. Il test copre i due formati dello schermo in Chrome.

## Fase 14F

### Come controllare uno spostamento tra stanze

1. Verifica nell'inventario che il dispositivo appartenga alla stanza di
   partenza e che la destinazione sia quella desiderata.
2. Se il piano propone entrambe le operazioni, seleziona insieme l'aggiunta
   alla nuova stanza e la rimozione dalla precedente. Controlla che riguardino
   lo stesso dispositivo. Esegui **Anteprima coda** e rivedi le due righe.
3. Dopo la conferma la coda esegue prima l'aggiunta e aggiorna l'inventario.
   Se non trova il dispositivo nella destinazione, salta la rimozione.
   Il dispositivo potrebbe essere in entrambe le stanze. Aggiorna l'inventario
   prima di riprovare. Una rimozione selezionata da sola non ha questa protezione.
4. Verifica che il dispositivo compaia solo nella stanza prevista tra le due.
   Per annullare una modifica diretta prepara una nuova operazione inversa.

Nella [prova reale](MATRICE_SERVIZI_14A_IT.md#fase-14f) abbiamo selezionato
per prima la rimozione. Il JavaScript del pannello ha invertito l'ordine
e verificato l'aggiunta. Abbiamo controllato a parte il risultato finale.
La prova ha usato proposte manuali, i servizi installati e il catalogo Alexa.
Il [test automatico](../tests/integration/test_panel_endpoint_lifecycle.py)
simula anche la mancata conferma della destinazione.

## Fase 14E

### Come rinominare un gruppo

1. Apri **Risolvi → Rinomina un gruppo Alexa**. Il modulo si trova in
   **Stanze**. Se l'elenco manca o è datato, premi **Aggiorna gruppi**.
2. Scegli il gruppo, scrivi il nuovo nome e premi **Prepara la rinomina**.
   L'operazione controlla l'identità sul catalogo e prepara una proposta.
   Se ci sono azioni in coda, rivedile prima di proseguire.
3. Controlla il passaggio dal vecchio al nuovo nome e premi **Anteprima coda**.
   La modifica riguarda il nome del gruppo su Alexa. I membri e le aree HA
   restano invariati. Puoi ancora annullare o svuotare la coda.
4. Con l'anteprima valida, apri i controlli, scrivi `EXECUTE` e premi
   **Applica le modifiche in coda**. Rivedi la lista e conferma.
5. Attendi **Rinomina verificata su Alexa**. Il pannello confronta il nome
   e l'identificativo con un nuovo inventario. Se il risultato è incerto,
   aggiorna i gruppi e verifica prima di riprovare.

**ASM-026 corretto.** Il suggeritore può anche preparare una proposta per
un nome tecnico univoco. I duplicati richiedono una verifica manuale.
Il servizio 39 classifica le rinomine valide tra quelle da riesaminare.
L'applicazione automatica 40 le salta.

Su una seconda istanza HA abbiamo provato i pulsanti fino all'anteprima
con AMP autenticato. Per la conferma, l'annullamento e la rilettura
automatica abbiamo usato il pannello in Chrome con un catalogo sintetico.
La [matrice](MATRICE_SERVIZI_14A_IT.md#fase-14e) separa i risultati.

## Fase 14D

**La rinomina di un gruppo dalla coda funziona con una proposta esplicita.**
Il servizio 38 ha creato un gruppo vuoto su Alexa. Il servizio 39 ha letto
una proposta preparata a mano in una cartella di prova e ha prodotto
il piano. La coda ha selezionato solo la rinomina del gruppo temporaneo.

La prova ha eseguito il JavaScript del pannello con Node.js, simulando
l'interfaccia di conferma. Le richieste sono passate dall'API del pannello
sulla seconda istanza HA. Il server ha verificato la revisione del piano,
l'anteprima e la conferma `EXECUTE`. La coda ha riletto i due report e
riconosciuto un'anteprima e una modifica riuscita. Una lettura separata
di Alexa ha confermato il nuovo nome e l'identificativo invariato.
Il servizio 44 ha poi eliminato il gruppo vuoto. La
[matrice](MATRICE_SERVIZI_14A_IT.md#fase-14d) riporta i controlli finali.

In questa versione il suggeritore segnalava il problema senza produrre
una rinomina da accodare. Il piano 39 indicava
`unsupported_or_not_implemented` anche per una rinomina eseguibile.
La [fase 14E](#fase-14e) corregge entrambi i problemi.

## Fase 14C · Coda, conferme e ripristini

L'API del pannello restituisce 400 se l'impronta indicata non corrisponde
al piano di esposizione, di regole o di riparazione. Anche la sincronizzazione
con un percorso di esclusione non supportato restituisce 400. Le risposte
indicano il campo da rivedere e omettono percorsi e impronte.

Con AMP autenticato, su quattro proposte di prova l'API HA ha prodotto
quattro permessi distinti e quattro report. Ciascun report indicava un
solo bersaglio in anteprima e corrispondeva alla revisione restituita.
Una revisione diversa ha prodotto 409. Dopo il test la cartella iniziale
è stata verificata nell'API e nella configurazione salvata.

Per verificare le quattro modifiche in coda, un processo separato ha caricato
i servizi installati con un catalogo Alexa simulato e la rete bloccata. Le
due rinomine, l'aggiunta e la rimozione hanno modificato il catalogo previsto.
Il pannello ha respinto una conferma incompleta (400), un piano modificato
e una destinazione cambiata (409). Sei riutilizzi del permesso di anteprima
sono stati respinti. Sono stati riletti 14 report, comprese le prove separate
di riparazione e ripristino.

Per annullare un'assegnazione HA, seleziona il report dell'esecuzione riuscita
e controlla l'anteprima. Il pannello consente solo la simulazione del ripristino.
L'esecuzione richiede il servizio HA 41. I tre file YAML si recuperano a mano
dalla copia indicata nel rispettivo report. La [matrice](MATRICE_SERVIZI_14A_IT.md#fase-14c)
separa le modifiche locali dalle prove con il catalogo simulato.

## Fase 14B · Ripetizione dopo le sei correzioni

La [matrice aggiornata](MATRICE_SERVIZI_14A_IT.md#rilievi) riporta i casi
precedenti e gli esiti ottenuti con la nuova installazione. Le 60 chiamate
singole sono state ripetute con i controlli di autorizzazione e di schema.

Nel pannello, una selezione vuota per l'approvazione YAML o delle regole
si ferma prima del servizio (409). Una scelta estranea alla fonte o un audit
passato alla pulizia al posto del piano produce un errore di validazione
(400). Le cinque richieste all'API del pannello hanno lasciato invariati i
report. Le prove locali eseguono il JavaScript della coda su dati sintetici
e controllano anche le richieste generate per otto sorgenti YAML.

Per ripetere una prova dopo l'aggiornamento, ricrea il piano sorgente,
seleziona le proposte nello stesso report e controlla la nuova anteprima.
Le approvazioni precedenti restano archiviate. Per provare l'esecuzione
sul cloud serve ancora un account dedicato.

## Fase 14A · Servizi diretti di Home Assistant

La [matrice dei 60 servizi](MATRICE_SERVIZI_14A_IT.md) distingue report,
anteprime, operazioni saltate e blocchi. Per ogni servizio è stata eseguita
una chiamata da amministratore, una da utente standard e una con un campo
estraneo. Tutte le chiamate dell'utente standard sono state respinte.
Le prove hanno usato le API dei servizi. La verifica dei pulsanti e delle
conferme del pannello resta descritta nelle sezioni precedenti.

**Nella versione esaminata in 14A**, una lista vuota poteva includere tutte
le regole proposte e un'azione estranea al piano YAML poteva arrivare
fino all'anteprima. Le due prove si sono fermate prima di
applicare modifiche. Il [registro dei sei rilievi](MATRICE_SERVIZI_14A_IT.md#rilievi)
include anche i falsi avvisi dopo la ricerca, i prerequisiti Matter, i campi
obbligatori dei moduli e la verifica della fonte del piano di pulizia.

## Fasi 11–13B · Collaudo su Home Assistant

La prova ha usato HAOS 18.4, Core 2026.12.2 e Alexa Media Player 5.24.1.
Senza AMP il flusso si ferma prima della registrazione. Con AMP installato
senza account si configura ASM e si ottiene un errore di sessione nel report.
Con AMP autenticato sono riusciti la lettura del catalogo, il confronto e
l'analisi. Nessuna scrittura cloud o prova di comando fisico.

| Caso | Verifica dopo la correzione |
|---|---|
| ASM-012 · Privacy | L'utente standard vede sulle 19 entità solo gli attributi HA per nome, icona e classe. Le API dati e azioni restituiscono 401. I percorsi restano nel riepilogo amministrativo. |
| ASM-013 · Disattivazione e rimozione | Senza YAML esplicito, zero servizi e zero entità, nessuna voce nel menu, pagina HTML e tre API a 404 per l'amministratore. Alla riattivazione o alla nuova aggiunta ritornano 60 servizi e 19 entità con gli stessi ID. I report rimangono invariati. |
| ASM-014 · Disponibilità | In una cartella vuota le entità sono indisponibili. Il controllo reale della sessione mostra `ok` senza piano. Un report di prova separato produce `error`, un conteggio zero e un avviso attivo. |
| ASM-015 · Opzioni | Il cambio di cartella e il ripristino agiscono subito. La nuova anteprima è necessaria dopo il cambio del client. |

L'utente standard riceve 401 anche via servizi diretti. Le quattro operazioni
di coda senza anteprima ricevono 409 per l'amministratore e 401 per l'utente
standard. Nessuna richiesta respinta produce nuovi report. La pagina HTML
statica dell'integrazione attiva è necessaria al caricamento dell'iframe.
Il comportamento con configurazione YAML esplicita e gli errori di scaricamento
delle piattaforme sono coperti dai test locali.

## Prove precedenti

### Fasi 4–6

- **Coda e permessi.** La selezione viene ricostruita dal piano. L'anteprima
  dura cinque minuti e vale una sola volta per utente, account, destinatario
  e versione del piano. Le prove coprono revoca, sostituzione del destinatario,
  doppio invio, scadenza, piano vuoto e azioni non univoche. Il gestore
  rifiuta i servizi richiesti da utenti privi di privilegi amministrativi.
- **Esiti.** Il pannello confronta il nome e l'impronta del report scritto
  dalla richiesta. La sola accettazione HTTP lascia l'esito incerto.
  Un'aggiunta alla stanza deve risultare nell'inventario prima della
  rimozione dipendente. La ricerca senza ID apre il modulo dedicato.
- **Prerequisiti.** Nel primo avvio simulato senza YAML si osservano 21 passi
  riusciti, un confronto saltato e 13 facoltativi assenti su 35. Con YAML
  minimo e secondo inventario si osservano 32 riusciti e tre controlli
  del bridge bloccati. Gli errori sono zero in entrambi i casi. `completed`
  indica i gestori terminati, `ok` i controlli riusciti. I conteggi precedenti
  sono disponibili in `legacy_counts`.

### Fasi 7–10

- **Navigazione.** In Chromium con dati sintetici abbiamo seguito una proposta
  fino alla coda, controllato la selezione conservata e confermato una singola
  azione simulata. La ricerca senza ID della skill apre il modulo senza invii.
  I dati eseguibili della vecchia coda vengono scartati.
- **Dashboard.** Le nove viste sono state provate a 1366 × 780 e 380 × 780,
  rispettivamente in tema chiaro e scuro, senza scorrimento orizzontale né
  eccezioni JavaScript. Sul telefono rimangono fisse le tre schede principali.
  La [matrice](MATRICE_COMANDI_IT.md) distingue azioni e schede informative.
- **Luci composte.** Il wizard blocca identificativi mancanti o coincidenti.
  Le prove coprono la scelta della modalità Matter, le tre anteprime YAML
  e la rimozione dei risultati precedenti dopo un blocco. Nessun dispositivo
  fisico è stato comandato.
- **Manuali.** Verificati i PDF del manuale e del riferimento, rispettivamente
  di 22 e 28 pagine. Controllati anche collegamenti, metadati e impronte.
- **Regressioni.** Su 826 casi dell'integrazione e 61 del repository, 879
  sono riusciti e 8 sono stati saltati. Sette dipendono da materiale locale
  escluso dalla distribuzione e uno dai permessi del sistema operativo.
  Compilazione Python e controllo della sintassi JavaScript riusciti.

## Rilievo iniziale prima delle correzioni

Le sezioni successive conservano il comportamento iniziale e i criteri con
cui riprodurre i difetti. Per lo stato attuale valgono i risultati sopra e
i [limiti del candidato](AI_HANDOFF.md).

### Cosa è stato provato

- Il pannello originale è stato caricato in Chromium con un profilo temporaneo,
  richieste intercettate localmente e dati sintetici. Nessuna connessione a un
  account o a un impianto. Provate le tre modalità, le nove viste a 1366 e 380
  pixel, la ricerca per servizio, 14 filtri, le schede e i pulsanti con
  attributo `data-service`. Le prove programmatiche controllano gli eventi
  anche per elementi nei menu chiusi. Non attestano la raggiungibilità di ogni
  riga dinamica con mouse, tastiera o lettore di schermo.
- Il catalogo rappresenta 59 servizi con 61 schede. Due varianti di esportazione
  e due varianti del piano stanze spiegano la differenza. 54 schede hanno
  pulsanti e 7 rinviano ad altri percorsi. A queste si aggiungono 60 pulsanti
  dichiarativi e il modulo Discovery, provato vuoto e compilato.
- Le 115 richieste generate riguardano 52 servizi distinti. Tutte conservano
  il servizio richiesto, superano la pulizia dei campi e lo schema registrato
  e partono senza esecuzione. Otto prove supplementari coprono i percorsi
  indiretti e i due rifiuti previsti. La matrice distingue i due gruppi.
- I gestori Python effettivi sono stati eseguiti in sequenza con registri HA
  simulati, inventario sintetico, sessione simulata, servizi HA locali e file
  temporanei. I servizi che consumano altri report possono quindi leggere
  quelli prodotti dai passaggi precedenti. Nessuna scrittura sul cloud o su HA.
  Il clic di conferma della coda ha raggiunto solo un intercettore JavaScript.
- Senza `alexa.yaml` e `scripts.yaml`, 34 delle 115 richieste generano eccezioni
  di prerequisito su 17 servizi distinti. Ripetendo il percorso con il solo
  `alexa.yaml` minimo e poi con entrambi i file, nessuna delle 115 genera
  eccezioni. Un report bloccato può comunque accompagnare una risposta HTTP 200.
- Non sono stati verificati il login reale, una nuova installazione, il
  microfono di Echo, le modifiche fisiche o l'adozione effettiva da Amazon.

### Correzioni proposte nella prima revisione

| Priorità | Percorso e prova | Correzione proposta e criterio di accettazione |
|---|---|---|
| P0 | **Coda persistente**. Con una vecchia rinomina, zero righe nel piano attuale e conferma esplicita, il browser invia una richiesta simulata. Lo stesso ID ora revocato resta nel conteggio delle azioni eseguibili. Con ID diverso la proposta è esclusa correttamente. | Salvare soltanto la selezione. Ricostruire permessi, dati e destinatario da un piano attuale univoco. Vincolare l'anteprima all'impronta della proposta, all'account e alla scadenza. Rifiutare anche sul server una richiesta obsoleta. Zero invii se manca la proposta, è cambiata, scaduta o revocata. |
| P0 | **Anteprima bloccata indicata come valida**. La scheda Discovery e il menu inviano dati vuoti. Il gestore risponde `BLOCKED` con `missing_skill_id`. Il pannello mostra «Anteprima generata» e restituisce `operation_ok=true`. Il modulo dedicato invece rifiuta l'input vuoto e con un ID genera una simulazione. | Fare aprire a entrambi i pulsanti lo stesso modulo. Preservare il motivo del blocco nella risposta. Distinguere espressamente gli stati bloccato, saltato, parziale, fallito e simulato. Una simulazione valida può avere `ok=false` perché la modifica non è stata eseguita. Verificare lo stato specifico del servizio. |
| P0 | **Avvio senza YAML**. «Aggiorna analisi» esegue un flusso di 35 passi. Senza YAML, 20 risultano completati, 3 falliscono direttamente e 12 sono saltati per dipendenza. Il conteggio di 15 errori incorpora i 12 saltati. Anche i riepiloghi vengono esclusi. Con YAML minimo il flusso restituisce 35/35, pur con report nativi bloccati per assenza di dati. | Individuare le capacità disponibili prima di pianificare il flusso. Garantire inventario, stanze e riepilogo anche senza skill. Separare mancante facoltativo, errore, saltato e bloccato. Distinguere servizi terminati e controlli funzionali riusciti. Mantenere i conteggi legacy per compatibilità e impedire il riuso silenzioso di report vecchi. |
| P0 | **Autorizzazioni**. Il pannello richiede un amministratore. La registrazione ordinaria dei servizi HA non dimostra lo stesso vincolo per chiamate dirette. La selezione AMP con più corrispondenze e filtro esplicito può scegliere la prima. Osservazioni sul codice, senza prova di accesso non autorizzato. | Verificare separatamente amministratore, utente standard e contesti interni autorizzati. Richiedere l'identificazione univoca dell'account. Aggiungere prove sui servizi che scrivono e preservare i controlli del controller interno. |

### Incoerenze iniziali nei percorsi

| Priorità | Osservazione | Correzione proposta |
|---|---|---|
| P1 | **Esito della coda**. Con una risposta positiva priva di riscontro, la rinomina simulata resta `ok=true` e `observed=false`. Il testo finale invita correttamente a verificare, ma il conteggio considera solo gli errori. | Per ogni azione correlare il report appena prodotto e verificare lo stato atteso. Separare inviata, confermata, incerta, bloccata e fallita. Non ritentare automaticamente. Conservare la verifica esistente prima di una rimozione dipendente. |
| P1 | **Vai alla coda** apre il menu esperto nella vista strumenti. Il pulsante di esecuzione resta nascosto. Il percorso guidato azzera la selezione prima di aggiungere una riga e lo scorrimento lascia chiusi due pannelli. | Aprire Risolvi, Piani operativi e i controlli di modifica in ordine, con focus sulla revisione. Mantenere la coda precedente o chiedere se sostituirla. Nessuna esecuzione al cambio vista. |
| P1 | **Guida e conferma**. Due scorciatoie «Genera anteprima» chiamano sempre `apply_policy`. La guida chiede di incollare un hash ma il campo accetta solo `EXECUTE`. L'esecuzione dal pannello riguarda due rinomine e due modifiche di appartenenza. | Rendere contestuali i pulsanti. Per YAML e regole indicare chiaramente dove termina l'anteprima e come usare il servizio HA documentato. Non ampliare i permessi per far coincidere la guida. |
| P1 | **Rimuovi dispositivo / stanza**. La stessa nota promette entrambe le operazioni in Risolvi. L'API pannello respinge la rimozione endpoint e accetta solo l'anteprima per il gruppo. Il controller interno è correttamente escluso. | Distinguere «Solo servizio HA», «Anteprima» e «Applicabile dopo revisione». Conservare i rifiuti. Mostrare sempre destinatario, effetto e recuperabilità. |
| P1 | **Dettagli e proposte**. La navigazione del gestore regole apre YAML e il consulente nomi apre Stanze. Entrambi i filtri escludono le proprie righe. Le verifiche di controllo per YAML e assegnazione stanze trovano invece la riga. I collegamenti alle proposte non trasmettono i singoli ID. | Passare ID della segnalazione, proposte e riferimento del report, aprire la sezione giusta e selezionare la riga. Se resta soltanto l'ultimo report, avvisare prima del cambio di fonte. |
| P1 | **Identità in Panoramica**. Due gruppi distinti con lo stesso nome e ID mascherati diversi sono mostrati come un solo oggetto. Identificativi grezzi e mascherati possono separare una proposta dalla causa. | Usare la chiave stabile della sorgente, includere il tipo di oggetto e l'ID del gruppo. Tenere separati i casi ambigui e disabilitare le applicazioni incerte. |
| P1 | **Luce composta**. «Crea la funzione principale» invia dati vuoti, genera una riga bloccata e zero frammenti. Il pannello non inoltra `verified_matter`. Il piano delle regole approvate senza selezione produce zero righe. | Richiedere master, relè e luce prima della generazione. Mostrare le capacità, il tipo di template e i prerequisiti. Collegare l'approvazione alle righe selezionate e bloccare i piani vuoti. |
| P1 | **Campi dei servizi**. Il modulo `build_native_dispatch_dry_run` offre `state_report_path` e il gestore lo legge, ma lo schema lo rifiuta. Altre 14 definizioni omettono un'opzione accettata dallo schema. | Testare l'opzione con percorso confinato e tipo di report corretto. Per le omissioni verificare separatamente alias e campi tecnici prima di decidere quali esporre. |
| P2 | **Storico, esportazione e ripristino**. CSV e Markdown sono distinti correttamente, ma il pannello non include `export_report` tra i report e l'esito resta sconosciuto. Il confronto selezionato controlla solo la risposta. Il ripristino predefinito simula l'ultimo report di riparazione. | Mostrare nome dell'artefatto ed esito del confronto correlato. Richiedere il report da ripristinare e mostrare le sole operazioni recuperabili. Evitare di presentarlo come annullamento della coda. |
| P2 | **Testi e spazio disponibile**. La descrizione del controllo voce promette una risposta effettiva. Restano pulsanti tecnici in inglese. A 380 × 780 l'intestazione avanzata occupa 263 px e sale a 637 con il menu esperto aperto nel percorso provato. | Usare «Analizza nomi e stanze» con indicazione di simulazione. Offrire un'unica raccolta di comandi ricercabile, con i dettagli tecnici su richiesta. Su telefono rendere fissa solo la navigazione essenziale. |

### Controlli da conservare

La ricerca ritrova ogni nome tecnico e i 14 filtri restituiscono le schede
attese. Il cambio di modalità porta alla vista prevista. Le prove con coda
vuota, conferma incompleta, annullamento nel dialogo e confronto senza
selezione non inviano richieste. Nessuna delle nove viste nel campione
vuoto ha prodotto errori JavaScript o eccedenze orizzontali della pagina.

## Riferimenti per le regressioni

Il codice del pannello è incorporato in stringhe Python. Cercare i simboli
nel [JavaScript](../custom_components/alexa_surface_manager/panel_js.py)
e nel [modello HTML](../custom_components/alexa_surface_manager/panel_template.py).

- Coda ed esiti — `loadQueueState`, `reconcileQueueWithPlanRows`,
  `queueExecuteSummary`, `runQueuedActions`, `runAction`, `reportHasFailure`.
- Navigazione — `renderGuidedWorklist`, `canonicalGuidedItems`,
  `canonicalSourceTarget`, `planRowsForCurrentView` e `openReportDetail`.
- Permessi e report — [panel.py](../custom_components/alexa_surface_manager/panel.py),
  [schemi](../custom_components/alexa_surface_manager/service_schemas.py),
  [metadati](../custom_components/alexa_surface_manager/services.yaml).
- Prerequisiti e conteggi — [flusso voce](../custom_components/alexa_surface_manager/service_handlers_voice.py).
