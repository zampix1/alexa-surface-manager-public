# Revisione del pannello prima della beta

**Aggiornamento dell'11 dicembre 2026.** Le tabelle di seguito conservano le
prove iniziali per permettere di riprodurre le regressioni. I risultati
successivi si riferiscono a prove locali con dati sintetici.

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

## Cosa è stato provato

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

## Correzioni prima di distribuire la beta

| Priorità | Percorso e prova | Correzione proposta e criterio di accettazione |
|---|---|---|
| P0 | **Coda persistente**. Con una vecchia rinomina, zero righe nel piano attuale e conferma esplicita, il browser invia una richiesta simulata. Lo stesso ID ora revocato resta nel conteggio delle azioni eseguibili. Con ID diverso la proposta è esclusa correttamente. | Salvare soltanto la selezione. Ricostruire permessi, dati e destinatario da un piano attuale univoco. Vincolare l'anteprima all'impronta della proposta, all'account e alla scadenza. Rifiutare anche sul server una richiesta obsoleta. Zero invii se manca la proposta, è cambiata, scaduta o revocata. |
| P0 | **Anteprima bloccata indicata come valida**. La scheda Discovery e il menu inviano dati vuoti. Il gestore risponde `BLOCKED` con `missing_skill_id`. Il pannello mostra «Anteprima generata» e restituisce `operation_ok=true`. Il modulo dedicato invece rifiuta l'input vuoto e con un ID genera una simulazione. | Fare aprire a entrambi i pulsanti lo stesso modulo. Preservare il motivo del blocco nella risposta. Distinguere espressamente gli stati bloccato, saltato, parziale, fallito e simulato. Una simulazione valida può avere `ok=false` perché la modifica non è stata eseguita. Verificare lo stato specifico del servizio. |
| P0 | **Avvio senza YAML**. «Aggiorna analisi» esegue un flusso di 35 passi. Senza YAML, 20 risultano completati, 3 falliscono direttamente e 12 sono saltati per dipendenza. Il conteggio di 15 errori incorpora i 12 saltati. Anche i riepiloghi vengono esclusi. Con YAML minimo il flusso restituisce 35/35, pur con report nativi bloccati per assenza di dati. | Individuare le capacità disponibili prima di pianificare il flusso. Garantire inventario, stanze e riepilogo anche senza skill. Separare mancante facoltativo, errore, saltato e bloccato. Distinguere servizi terminati e controlli funzionali riusciti. Mantenere i conteggi legacy per compatibilità e impedire il riuso silenzioso di report vecchi. |
| P0 | **Autorizzazioni**. Il pannello richiede un amministratore. La registrazione ordinaria dei servizi HA non dimostra lo stesso vincolo per chiamate dirette. La selezione AMP con più corrispondenze e filtro esplicito può scegliere la prima. Osservazioni sul codice, senza prova di accesso non autorizzato. | Verificare separatamente amministratore, utente standard e contesti interni autorizzati. Richiedere l'identificazione univoca dell'account. Aggiungere prove sui servizi che scrivono e preservare i controlli del controller interno. |

## Percorsi da rendere coerenti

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

## Controlli da conservare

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
