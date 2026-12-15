# Manuale utente — Alexa Surface Manager

> **Prima di iniziare.** Questa anteprima tecnica è destinata alle prove in
> un ambiente isolato. Parti dall'inventario e confronta i dati prima di
> intervenire. La [revisione del pannello](VERIFICA_PANNELLO_IT.md) e la
> [matrice dei servizi](MATRICE_COMANDI_IT.md) descrivono le prove locali.

> **Versione integrazione:** `0.1.0-beta.2` · **Dominio:** `alexa_surface_manager`
> Il manuale copre il pannello per gli amministratori. Il riferimento
> tecnico distingue 59 servizi per gli utenti e un controller interno.

---

## 1. Introduzione

**Alexa Surface Manager (ASM)** è un'integrazione personalizzata di Home Assistant che ti aiuta a **vedere, verificare e — solo con la tua conferma esplicita — correggere** ciò che il tuo account Amazon Alexa espone realmente.

### Che cos'è la "superficie Alexa"
Con **superficie Alexa** intendiamo tutto ciò che, dal punto di vista di Amazon, è visibile e comandabile nel tuo account: i **dispositivi/endpoint**, le **stanze e i gruppi**, i **nomi** con cui li chiami a voce, la loro **prontezza vocale** e la **policy di esposizione** definita nei file YAML. ASM lavora su questa superficie: la fotografa, la confronta con Home Assistant e con i tuoi file di configurazione, e propone correzioni.

### Che cosa gestisce
- **Inventario** di dispositivi, stanze/gruppi e associazioni Alexa.
- **Verifiche (audit)** tra Alexa e Home Assistant, e tra Alexa e i file `alexa.yaml`/policy.
- **Prontezza vocale** (nomi ambigui, doppioni, dispositivi senza stanza).
- **Compatibilità** con il bridge nativo e i dispositivi multi-funzione.
- **Esposizione**: cosa Alexa vede o ignora, tramite file di policy.
- **Correzioni** (rinomina, appartenenza gruppi, scrittura file di policy) sempre con anteprima prima.
- **Luci composte.** Il pannello prepara i modelli. Una volta installato, un modello Matter può comandare il relè e la lampadina tramite il controller interno di ASM (§4).

### Che cosa NON sostituisce
- Non sostituisce **Alexa Media Player (AMP)**: ASM **legge e riutilizza il materiale di autenticazione di AMP** senza modificarne i file di sessione. Il client Alexa autenticato che ne risulta è usato **sia per le letture sia per le mutazioni esplicitamente autorizzate**; ASM **non ha un login Amazon indipendente**. (In altre parole: l'accesso ad Amazon non è nel complesso di sola lettura — le operazioni di applicazione usano lo stesso client autenticato.)
- Non sostituisce l'**app Alexa** né l'onboarding di un account Amazon.
- Non sostituisce lo skill **HAASKA/AASKA** né la configurazione AWS.

### Relazioni
- **Home Assistant** — ASM è un'integrazione con pannello laterale riservato agli amministratori; legge aree ed entità di HA.
- **Alexa Media Player (AMP)** è obbligatorio. L'accesso ad Alexa richiede una sessione valida in AMP.
- **`alexa.yaml`** — file di esposizione HAASKA/AASKA (opzionale): ASM lo verifica contro la realtà Alexa e può modificarlo su piano approvato.
- **HAASKA / smart-home skill** — ASM ne *verifica* compatibilità e prontezza, ma non configura lo skill.

> ⚠️ **API Amazon private e non documentate.** ASM si appoggia a interfacce Alexa private (la stessa classe usata da AMP). **Amazon può cambiarle o interromperle in qualsiasi momento senza preavviso** e il loro uso potrebbe violare i Termini di Servizio di Amazon. Valuta tu stesso questo rischio. Trattandosi di anteprima tecnica, installala solo se sei un amministratore esperto.

---

## 2. Prima di iniziare

### Requisiti

- Usa un **account amministratore attivo** di Home Assistant per accedere ai dati del pannello ed eseguire i servizi.
- Installa **Alexa Media Player (AMP)**. Puoi configurare ASM anche senza una sessione valida. Per leggere l'inventario accedi prima ad Alexa tramite AMP.
- Prima di modifiche o eliminazioni prepara un **backup completo e verificato** di HA. Conserva anche i file di configurazione e i report di esecuzione. Ripristinare il backup non annulla le operazioni su Amazon.

### Installazione con Marketplace

Da Home Assistant 2026.11 [HACS è integrato in Marketplace](https://www.hacs.xyz/docs/marketplace/).
Prima di iniziare salva un backup. Scegli un solo metodo di installazione.

1. Vai in **Impostazioni → Marketplace → Aggiungi da link** e incolla
   `https://github.com/zampix1/alexa-surface-manager-public`.
   Completa il [collegamento a GitHub](https://www.home-assistant.io/integrations/marketplace/#connecting-github)
   quando richiesto. Se compare la scelta del tipo, seleziona **Integrazione**.
2. Apri **Alexa Surface Manager**. Includi le versioni preliminari e seleziona
   `0.1.0-beta.2`. Se vedi una sigla di sette caratteri, stai guardando
   una revisione del ramo di sviluppo. Apri il menu ⋮ per scegliere
   **Installa un’altra versione** e controlla la versione prima di confermare.
3. Riavvia Home Assistant se richiesto. Alla prima installazione aggiungi
   l’integrazione da **Impostazioni → Dispositivi e servizi**. Se ASM è
   già configurato, conserva la voce esistente.

### Aggiornamento dalla beta.1 con Marketplace

1. Salva un backup. Apri la scheda di ASM nel Marketplace, includi le
   **versioni preliminari** e aggiorna le informazioni del repository.
2. In **Impostazioni → Aggiornamenti** seleziona ASM. Verifica che la
   versione proposta sia `0.1.0-beta.2` e premi **Aggiorna**.
3. Riavvia Home Assistant. Aggiorna di nuovo la scheda e controlla la
   versione installata. Apri **Panoramica** e verifica i tuoi report.
   Mantieni la configurazione esistente.

La [matrice di collaudo](MATRICE_SERVIZI_14A_IT.md#fase-18a) descrive
le prove sul Marketplace. Se il tag desiderato non appare, per una nuova
installazione puoi scegliere il pacchetto manuale.

### Installazione manuale e opzioni

1. Estrai lo ZIP della beta. Copia la cartella `custom_components/alexa_surface_manager` in `<config>/custom_components/`. Verifica che il file `manifest.json` sia direttamente in `<config>/custom_components/alexa_surface_manager/` e riavvia Home Assistant.
2. Apri **Impostazioni → Dispositivi e servizi → Aggiungi integrazione** e scegli **Alexa Surface Manager**. Con un solo account AMP lascia vuoto `account`. La configurazione iniziale non contatta Alexa e non crea report.
3. Quando salvi le opzioni, Home Assistant ricarica automaticamente ASM. Prima di applicare modifiche genera una nuova anteprima.

**Rimozione.** Se rimuovi o disabiliti l'ultima configurazione attiva, la voce nella barra laterale e i servizi scompaiono. Anche per un amministratore, la pagina HTML e le API di ASM restituiscono HTTP 404 finché non aggiungi o riattivi l'integrazione. I file locali restano sul disco.

**Configurazione YAML.** Se hai dichiarato esplicitamente `alexa_surface_manager:` in `configuration.yaml`, ASM torna a usare quelle impostazioni quando rimuovi o disabiliti la configurazione creata dall'interfaccia. In questo caso il pannello e i servizi restano disponibili.

> **Privacy dei report.** Aprire una vista non genera report. Anche un controllo in sola lettura può salvare in `<config>/<output_dir>/` nomi di dispositivi, stanze e identificatori in chiaro. Conserva questi file in locale.

---

## 3. Modello mentale

Poche definizioni pratiche che useremo in tutto il manuale.

- **Endpoint Alexa** — un dispositivo così come lo vede Amazon (una luce, una presa, un gruppo comandabile).
- **Dispositivo Home Assistant** — l'entità/dispositivo lato HA, che può corrispondere (o no) a un endpoint Alexa.
- **Area HA** — il raggruppamento per stanza in Home Assistant.
- **Gruppo/Stanza Alexa** — il raggruppamento lato Amazon; non sempre coincide con l'area HA.
- **Inventario (inventory)** — la fotografia letta da Alexa di endpoint, stanze e associazioni.
- **Verifica (audit)** — confronto tra due realtà (Alexa↔HA, oppure `alexa.yaml`↔Alexa) che **segnala** differenze senza cambiare nulla.
- **Rilievo (finding)** — un singolo problema individuato da una verifica, con priorità.
- **Report** — un documento generato e salvato localmente.
- **Artefatto di staging** — un file di lavoro (editor, piano, anteprima) che *prepara* una futura modifica senza applicarla.
- **Anteprima / prova a vuoto (preview/dry-run)** — l'esecuzione in modalità "prova" che calcola *cosa cambierebbe*, senza toccare Alexa né i file reali.
- **Esegui / applica (execute/apply)** — l'esecuzione reale del piano già rivisto.
- **Source hash** — impronta SHA-256 del report sorgente approvato. Tre servizi la usano per verificare che il piano sia quello che hai esaminato (§6).
- **Backup** — copia `.bak_*` del file, creata automaticamente dai tre servizi che scrivono file protetti, prima di sovrascrivere.
- **Rollback** — annullamento di un'applicazione precedente. **Esiste solo per alcune azioni** (vedi §16); non è universale.
- **File protetto** — `alexa.yaml`, `ignore.yaml`, `semantic_devices.yaml`: scritti solo in modo controllato, con backup.

### Il flusso di lavoro sicuro

```mermaid
flowchart LR
    A[Inventario] --> B[Audit / verifica]
    B --> C[Anteprima / dry-run]
    C --> D[Revisione del report]
    D --> E[Applica con conferma]
    E --> F[Verifica il risultato]
    F --> G{Rollback disponibile?}
    G -- sì --> H[Ripristino azioni reversibili]
    G -- no --> I[Recupero manuale / .bak / ri-sincronizzazione]
```

La regola d'oro: **non si applica mai qualcosa che non si è prima visto in anteprima e rivisto.**

---

## 4. Il pannello in cinque minuti

Dalla barra laterale apri **Alexa Surface Manager**. Inizia con una stanza
e una domanda concreta, per esempio perché due luci rispondono allo stesso nome.

| Dove andare | Che cosa puoi fare |
| --- | --- |
| **Panoramica** | Premi **Aggiorna analisi**. Cerca il dispositivo, leggi la causa e verifica quando è stato osservato. Apri una proposta per conoscere l'effetto. |
| **Risolvi** | Esamina le differenze, apri i dettagli della proposta e controlla i destinatari in **Piani operativi**. Usa **Vai a sezione** per Stanze, Voce/YAML o Compatibilità Alexa. |
| **Strumenti avanzati** | Cerca uno strumento per nome, effetto o codice servizio. Puoi filtrare per categoria e tipo di operazione. Da **Vai a sezione** raggiungi Inventario, Storico e Tutto. |

### Gestire un dispositivo senza partire da una segnalazione

Apri **Risolvi → Gestisci un dispositivo Alexa → Aggiorna elenco**.
Cerca il nome del dispositivo o della stanza. Controlla l'identità e
le assegnazioni mostrate. Puoi cambiare il nome su Alexa, aggiungere una
stanza, spostare il dispositivo o rimuovere una singola appartenenza.
La rimozione conserva il dispositivo nel catalogo. Le aree HA, gli ID delle
entità e le automazioni restano invariati.

**Trovare una luce fra centinaia di dispositivi.** La ricerca copre tutte
le pagine. Scrivi parte del nome, un alias, la stanza o il produttore.
Puoi combinare parole in ordine diverso e omettere gli accenti. Se conosci
l’ID HA, incollalo intero per trovare la corrispondenza esatta. Usa
**Precedenti** e **Successivi** per scorrere 50 risultati alla volta.
Per uno spostamento filtra la destinazione. Per una rimozione filtra
la stanza di partenza. Anche il modulo di rinomina dei gruppi offre un
campo di ricerca quando i gruppi sono più di 50.

**Distinguere due dispositivi omonimi.** Attiva **Solo nomi duplicati**.
Il numero indica quanti dispositivi hanno in comune un nome o un alias
prima di applicare la ricerca. Due voci possono corrispondere a due lampade
diverse. Controlla l’entità HA, il produttore e le stanze. Se riconosci la
lampada giusta, scegli **Rinomina su Alexa** e usa un nome libero, per
esempio «Lampada parete nord». Dopo la conferma verifica il nuovo nome
e cerca quello precedente per controllare l’altra lampada. Un alias ancora
condiviso può mantenere la segnalazione. ASM non unisce né cancella le voci.

Se una voce è disabilitata, i dati utilizzabili per il comando sono ambigui.
La sola stanza non basta a identificare il destinatario. Distingui i nomi
nell’app Alexa, poi premi **Aggiorna elenco**. Aggiorna anche se il
caricamento si interrompe o l’inventario cambia durante la lettura.

**Prepara la modifica** verifica la selezione sul catalogo e apre la coda.
Se la coda è già occupata, rivedi prima le azioni presenti. Per uno
spostamento tieni insieme le due righe. Esegui **Anteprima coda**, apri i
controlli, digita `EXECUTE` entro cinque minuti e conferma la lista.
Attendi **Verificato su Alexa**. Se l’esito è incerto premi **Torna ai dispositivi**
e **Aggiorna elenco**. Se il dispositivo compare in entrambe le stanze,
verifica la destinazione prima di rimuovere l’assegnazione precedente.

La [procedura completa](USO_QUOTIDIANO_IT.md#rinominare-o-spostare-un-dispositivo)
riassume le quattro operazioni disponibili e le opzioni per annullare la proposta.

### Rinominare un gruppo

In **Risolvi** scegli **Rinomina un gruppo Alexa**. Premi **Aggiorna gruppi**,
seleziona il gruppo e indica un nome libero. Premi **Prepara la rinomina**.
Rivedi la proposta nella coda e segui i passaggi di conferma. Dopo la modifica
verifica nome e membri nell’elenco delle stanze.

### Dal rilievo alla conferma

1. Controlla che l'oggetto sia univoco. Due stanze omonime possono avere
   identificativi diversi. Se il collegamento al piano è incerto, aggiorna i dati.
2. Leggi la proposta e apri l'anteprima. **Vai alla coda** apre i controlli
   di revisione. Aggiungere una proposta conserva la selezione precedente.
3. Controlla tutte le righe. Esegui **Anteprima coda**. Il pannello permette
   di applicare solo rinomine di dispositivo o di gruppo e aggiunte o
   rimozioni di un dispositivo da un gruppo.
4. Per queste quattro operazioni, entro cinque minuti digita `EXECUTE` e
   conferma l'elenco. Il pannello richiede un piano di massimo 24 ore.
   Un cambio di account, destinatario o piano invalida l'anteprima.
   Ricaricare la pagina richiede una nuova anteprima.
5. Rileggi l'inventario. Se il risultato è incerto controlla che cosa è
   davvero cambiato prima di riprovare. Un trasferimento in coda richiede
   un'aggiunta verificata prima di rimuovere la vecchia appartenenza.

I piani YAML e delle regole arrivano in anteprima. Le modifiche ai file
richiedono il servizio HA dedicato. L'eventuale `expected_source_hash` va
nei dati del servizio. Il campo di conferma della coda accetta solo `EXECUTE`.

### Relè e lampadina come una sola luce

1. In **Strumenti avanzati** cerca **Crea una luce composta** e premi
   **Scegli le entità**. Inserisci il relè di alimentazione, la lampadina
   intelligente e un nuovo identificativo per la luce unica. Imposta nome
   e area se li conosci.
2. **Standard con script HA** richiede gli script di accensione, spegnimento
   e gestione delle funzioni selezionate. **Matter con verifica dei comandi**
   richiede una lampadina registrata con Matter, ASM attivo e una relazione
   univoca fra i tre identificativi nella configurazione semantica.
3. Lascia vuota la scelta delle funzioni per usare il rilevamento automatico.
   Per una lampadina CCT puoi scegliere luminosità e temperatura del bianco.
   Prima di aggiungere il colore verifica le modalità dichiarate in HA.
   Se l’anteprima segnala una funzione incompatibile, correggi la selezione.
4. Premi **Genera anteprima YAML**. Rivedi le capacità rilevate, gli
   avvisi e i tre frammenti per la luce, la relazione fra entità e
   l'esposizione ad Alexa. Se mancano azioni degli script, configurale prima
   dell’uso. Il piano locale richiede installazione manuale e prova fisica.

**Controllo dopo l’installazione.** Comanda la luce composta da HA.
Parti con il relè spento e attendi che la lampadina torni raggiungibile.
Prova il minimo e il massimo, poi passa dal bianco a un colore saturo
se supportato. Allo spegnimento controlla anche lo stato del relè.
Quando manca alimentazione, HA può mostrare l’ultimo stato della
lampadina anche per alcuni minuti.

**Se la verifica fallisce.** La lampadina può avere ricevuto il comando.
Prima di ripeterlo controlla in HA modalità, tonalità, saturazione e
luminosità. Se imposti la luminosità alla riaccensione, ASM attende una
risposta Matter sia per lo stato sia per il livello. Dalla beta.2, se il
livello all’avvio o il colore RGB o HS non corrispondono alla richiesta,
ASM può ripetere la lettura entro il tempo di verifica. Il comando viene
inviato una sola volta. La [prova su due luci Matter](MATRICE_SERVIZI_14A_IT.md#fase-18b)
descrive i riscontri dei dispositivi.

---

## 5. Capire i badge e gli effetti

I badge del pannello indicano il tipo di operazione, ma per usare ASM in sicurezza conviene ragionare su **cinque effetti distinti**: (1) effetto su Alexa, (2) effetto su Home Assistant, (3) effetto sui file locali, (4) gate di esecuzione, (5) disponibilità di rollback.

Chiarimenti importanti:
- **"Sola lettura rispetto ad Alexa" non significa "nessun file locale".** Molte operazioni non toccano Alexa ma **scrivono comunque un report** sul disco.
- **Operazione che scrive un report** — legge/consulta e lascia un documento locale (nessuna mutazione).
- **Operazione di anteprima/staging** — produce un file di lavoro (editor/piano/anteprima) che prepara una futura modifica.
- **Mutazione Alexa** — cambia qualcosa nell'account Amazon (rinomina, appartenenza gruppi, eliminazione, avvio discovery).
- **Mutazione Home Assistant** — cambia qualcosa in HA (assegnazione area di un'entità).
- **Scrittura di file protetto** — modifica `alexa.yaml`, `ignore.yaml` o `semantic_devices.yaml`.
- **Cancellazione locale** — elimina file di report dal disco.

### Le quattro classi operative

| Classe | Quante | Bersaglio esterno | Effetto locale | Gate richiesto | Rollback |
|---|---|---|---|---|---|
| **RO** (sola lettura, nessun file) | **0** | — | nessuno | nessuno | n/a |
| **LW** (scrive un report) | **25** | Alexa in lettura o nessuno | report | nessuno | n/a |
| **PX** (anteprima/staging) | **18** | Alexa in lettura o nessuno | artefatto di staging | prova a vuoto | n/a |
| **MUT** (mutazione) | **17** | Alexa / Home Assistant / file protetti / cancellazione | report, scrittura protetta, cancellazione o evento | da `execute` a `execute+confirm` (hash su 3 servizi) | limitato |

> I 17 servizi MUT includono il controller interno `control_master_light`. Questo servizio pubblica un evento di esito e non scrive file. Per comandare la luce richiede `execute` e `confirm`.

Non serve memorizzare quale servizio è in quale classe: il pannello mostra il badge, e questo manuale ti guida caso per caso. Tieni a mente solo la gerarchia: **consultare (LW) < preparare (PX) < applicare (MUT)**.

---

## 6. Modello di sicurezza

ASM è costruito attorno al principio **"anteprima prima, applica solo con conferma"**. Ecco i meccanismi reali.

- **`execute` è predefinito a `false`.** Se non chiedi esplicitamente l'esecuzione, l'operazione resta una prova a vuoto.
- **`confirm` è richiesto solo per alcuni servizi.** I piani di applicazione (esposizione, policy, riparazioni, autofix, sync stanze, discovery) e le **eliminazioni** richiedono `execute` **e** `confirm`. Alcune mutazioni singole (rinomina, aggiunta/rimozione da un gruppo) richiedono **solo `execute`**. **Non dare per scontato che ogni mutazione richieda `confirm`.**
- **Nel pannello si digita `EXECUTE`.** La coda richiede di scrivere la parola `EXECUTE` per abilitare l'esecuzione delle azioni che la prevedono.
- **`expected_source_hash`** è facoltativo per `apply_policy`, `apply_alexa_yaml_plan` e i piani ordinari di `apply_repair_plan`. Per le correzioni fisiche indica `sections: [physical_changes]` anche in anteprima. **Per eseguirle serve l'impronta** del piano approvato.
- **Il pannello può imporre protezioni più severe delle chiamate di servizio grezze.** Alcune azioni che dal pannello sono forzate a prova a vuoto possono invece essere eseguite con una chiamata di servizio diretta. Le automazioni e le chiamate manuali possono quindi aggirare parte della guida del pannello.
- **Backup automatici.** Prima di sovrascrivere un file protetto, ASM salva una copia `.bak_...` con un nome univoco. La copia conserva tutti i byte originali.
- **Il rollback è limitato, non universale** (vedi §16).

> ⚠️ **Quattro avvertenze da non dimenticare.**
> 1. Non automatizzare mai `execute` alla cieca.
> 2. Non dare per scontato che ogni mutazione richieda `confirm`.
> 3. Non dare per scontato che ogni applicazione supporti il rollback.
> 4. Non applicare mai senza aver prima letto il report di prova a vuoto.

---

## 7. Primo avvio

1. Usa un amministratore attivo e verifica che la selezione di Alexa Media
   Player identifichi un solo account. Controlla la sessione da **Strumenti avanzati**.
2. Torna in **Panoramica** e premi **Aggiorna analisi**. Puoi farlo anche
   senza `alexa.yaml`. Le verifiche che lo richiedono restano facoltative.
   Un file esistente ma malformato richiede invece una correzione.
3. Leggi il riepilogo. La prima analisi può saltare il confronto perché
   manca un secondo inventario. Conta separatamente i controlli riusciti,
   bloccati, saltati, facoltativi assenti e falliti.
4. Scegli un dispositivo. Verifica nome, stanza e data della fonte.
   Le analisi dei comandi simulano possibili abbinamenti. Per sapere come
   risponde l'Echo serve una prova vocale separata.

---

## 8. Routine operativa

Routine pratiche e finite. Tutte iniziano da operazioni di consultazione.

- **Controllo quotidiano rapido.** In **Strumenti avanzati** cerca **Verifica la sessione Alexa**, poi **Prossime azioni consigliate**. Quest’ultimo riepilogo usa i report disponibili. Per rinnovarli scegli **Panoramica → Aggiorna analisi**.
- **Verifica settimanale:** aggiorna inventario → audit Alexa↔HA → prontezza vocale. Leggi i rilievi; pianifica correzioni solo se necessario.
- **Dopo aver aggiunto/rimosso un dispositivo Alexa:** aggiorna inventario → drift post-discovery → verifica che compaia/scompaia come atteso.
- **Dopo aver cambiato stanze/gruppi Alexa:** aggiorna inventario → elenco stanze → audit Alexa↔HA.
- **Dopo aver cambiato aree in Home Assistant:** audit Alexa↔HA → eventuale suggerimento aree; valuta se allineare.
- **Dopo aver modificato `alexa.yaml`:** audit dell'esposizione → anteprima → (se serve) applica con conferma.
- **Dopo aver modificato `ignore.yaml` o `semantic_devices.yaml`:** valida la policy → anteprima → (se serve) applica.
- **Dopo una nuova autenticazione di AMP:** controlla la sessione Alexa; se valida, aggiorna l'inventario.
- **Dopo un aggiornamento di Home Assistant:** verifica che il pannello sia presente, la sessione valida e l'inventario leggibile.

---

## 9. Interpretare gli stati

Le **19 entità diagnostiche** di ASM comprendono 18 sensori e un sensore binario di attenzione. Ogni sensore diventa disponibile quando il suo report contiene un valore valido. Per esempio, puoi già leggere lo stato della sessione mentre manca il confronto fra due inventari. **Non disponibile** indica un dato mancante o non valido. Uno zero è un conteggio valido. Il sensore binario riassume i segnali disponibili.

Un **report generato** documenta l'analisi. Un'**anteprima** simula
l'effetto. Una **modifica con riscontro** richiede il report specifico
dell'operazione. **Incerto** significa che il pannello non ha potuto
confermare l'esito. **Bloccato** segnala un prerequisito mancante,
**saltato** un passaggio omesso e **parziale** una copertura incompleta.

In **Storico** scegli il report prima di simulare un ripristino. Sono
disponibili le riparazioni e le assegnazioni di area con operazioni
inverse registrate. La coda non ha un annullamento generale.

- **Sano (healthy)** — sessione valida, pochi o nessun rilievo critico. Nessuna azione necessaria.
- **Attenzione (attention)** — rilievi non critici (es. nomi ambigui, qualche dispositivo senza stanza). Pianifica una correzione con calma.
- **Critico (critical)** — problemi che richiedono intervento (es. sessione non valida, molti dispositivi non raggiungibili).
- **Report vecchio (stale)** — stai guardando dati non aggiornati: rigenera prima di decidere.
- **Report mai generato** — la sezione è vuota perché non hai ancora eseguito l'operazione che lo produce.
- **Inventario parziale** — la lettura da Alexa è incompleta (spesso per sessione instabile o throttling): non applicare correzioni su una fotografia parziale.
- **Sessione fallita** — AMP non ha una sessione valida: il problema è a monte, si risolve in AMP.
- **Throttling** — Amazon sta limitando le richieste: attendi e riprova più tardi, non insistere.
- **Dispositivo Alexa/AMP previsto come non disponibile** — un dispositivo noto per essere offline: non è un errore di ASM.
- **Guasto dell'intera integrazione** — il pannello non carica o i servizi non rispondono: vedi Troubleshooting (§18).
- **Entità diagnostiche vecchie/orfane** — dopo una migrazione di dominio possono restare vecchie entità: non indicano un guasto in sé.
- **Numero di rilievi ≠ guasto di servizio** — un alto numero di rilievi segnala cose da sistemare, non necessariamente un malfunzionamento dello strumento.

---

## 10. Casi pratici

Ogni caso segue la stessa struttura. Il "livello di rischio" si riferisce all'azione **massima** descritta; le prime azioni restano sempre sicure.

### A. Verificare la sessione Alexa
- **Situazione:** vuoi sapere se ASM può ancora leggere Alexa.
- **Cosa significa probabilmente:** controllo di routine, o sospetto che AMP sia scaduto.
- **Dove andare:** Stato.
- **Prima azione sicura:** controlla la sessione Alexa.
- **Report/risultato atteso:** esito di sessione valida/non valida (crea un report locale).
- **Eventuale correzione:** se non valida, ri-autentica AMP.
- **Come verificare:** ripeti il controllo.
- **Ripristino/limite:** nessuna mutazione, nulla da annullare.
- **Rischio:** basso.

### B. Aggiornare l'inventario
- **Situazione:** vuoi la fotografia aggiornata dei dispositivi Alexa.
- **Cosa significa:** stai per rileggere, non modificare.
- **Dove andare:** Inventario.
- **Prima azione sicura:** aggiorna inventario.
- **Report/risultato atteso:** un report `inventory_*.json` con conteggi aggiornati.
- **Eventuale correzione:** nessuna.
- **Come verificare:** i conteggi corrispondono alle attese.
- **Ripristino/limite:** nessuna mutazione Alexa; resta un report sul disco.
- **Rischio:** basso.

### C. Nuovo dispositivo non visibile
- **Situazione:** hai aggiunto un dispositivo ma Alexa non lo vede.
- **Cosa significa:** potrebbe mancare la discovery Amazon, o l'esposizione via `alexa.yaml`.
- **Dove andare:** Inventario, poi Voce/YAML.
- **Prima azione sicura:** aggiorna inventario e verifica se compare.
- **Report/risultato atteso:** presenza/assenza dell'endpoint.
- **Eventuale correzione:** se serve, avvia discovery Amazon (§13), oppure correggi l'esposizione.
- **Come verificare:** drift post-discovery / audit esposizione.
- **Ripristino/limite:** la **discovery Amazon non è annullabile**.
- **Rischio:** medio (se avvii la discovery).

### D. Alexa e HA non concordano
- **Situazione:** un dispositivo appare diverso tra Alexa e Home Assistant.
- **Cosa significa:** disallineamento tra le due superfici.
- **Dove andare:** Stato/Applica.
- **Prima azione sicura:** esegui l'audit Alexa↔HA.
- **Report/risultato atteso:** elenco delle differenze.
- **Eventuale correzione:** prepara un piano di riparazione (anteprima), poi applica se convincente.
- **Come verificare:** ripeti l'audit dopo l'applicazione.
- **Ripristino/limite:** il piano di riparazione ha azioni reversibili (rinomina, appartenenza) tramite rollback; le eventuali eliminazioni no.
- **Rischio:** alto (se applichi).

### E. Dispositivo senza stanza

In **Risolvi → Gestisci un dispositivo Alexa** scegli **Aggiungi a una
stanza** e seleziona la destinazione. Se desideri prima un suggerimento
basato sulle aree HA, consulta **Stanze**. Dopo la conferma verifica la
nuova appartenenza. Per annullarla usa **Rimuovi da una stanza**.

### F. Stanza Alexa errata

Scegli **Sposta in un’altra stanza**. ASM aggiunge il dispositivo alla
destinazione e ne verifica la presenza prima di rimuoverlo dalla stanza
di partenza. Se la verifica fallisce, aggiorna l'elenco e controlla entrambe
le stanze. Per tornare indietro prepara lo spostamento inverso (§12).

### G. Area Home Assistant errata
- **Situazione:** l'area di un'entità in HA è sbagliata.
- **Cosa significa:** qui il bersaglio è **Home Assistant**, non Alexa.
- **Dove andare:** Stanze.
- **Prima azione sicura:** suggerimenti di aree (anteprima).
- **Report/risultato atteso:** proposte di riassegnazione area.
- **Eventuale correzione:** applica i suggerimenti di area (**mutazione HA**).
- **Come verificare:** controlla l'area dell'entità in HA.
- **Ripristino/limite:** reversibile (riassegnazione area inversa tramite rollback).
- **Rischio:** medio/alto.

### H. Gruppo Alexa incoerente
- **Situazione:** un gruppo Alexa contiene membri inattesi.
- **Dove andare:** Stanze / Inventario.
- **Prima azione sicura:** elenco stanze/gruppi + audit.
- **Report/risultato atteso:** composizione del gruppo.
- **Eventuale correzione:** aggiungi/rimuovi membri (mutazione Alexa, solo `execute`).
- **Come verificare:** rileggi l'elenco stanze.
- **Ripristino/limite:** aggiunta e rimozione sono l'una l'inversa dell'altra (reversibili).
- **Rischio:** medio.

### I. Comandi vocali non pronti
- **Situazione:** alcuni comandi vocali non funzionano.
- **Dove andare:** Voce/YAML, Stato.
- **Prima azione sicura:** verifica di prontezza vocale + report comandi.
- **Report/risultato atteso:** elenco dei problemi (nomi ambigui, doppioni).
- **Eventuale correzione:** rinomina consigliata o correzione esposizione.
- **Come verificare:** ripeti l'analisi e verifica separatamente il comando sull'Echo interessato.
- **Ripristino/limite:** la rinomina è reversibile (rinomina all'indietro).
- **Rischio:** medio.

### J. `alexa.yaml` con voci orfane
- **Situazione:** `alexa.yaml` contiene voci che non corrispondono più a nulla.
- **Dove andare:** Voce/YAML.
- **Prima azione sicura:** audit dell'esposizione.
- **Report/risultato atteso:** voci orfane / entità mancanti.
- **Eventuale correzione:** piano di pulizia → anteprima file → piano approvato → applica.
- **Come verificare:** ripeti l'audit.
- **Ripristino/limite:** l'applicazione crea un backup `.bak`; **non** esiste un rollback di servizio → ripristino manuale dal `.bak`.
- **Rischio:** alto.

### K. Escludere un dispositivo tramite `ignore.yaml`
- **Situazione:** vuoi che ASM ignori un dispositivo.
- **Dove andare:** Voce/YAML o Strumenti.
- **Prima azione sicura:** valida la policy attuale.
- **Report/risultato atteso:** conferma di validità.
- **Eventuale correzione:** editor policy → anteprima → piano approvato → applica (scrive `ignore.yaml`).
- **Come verificare:** rivalida la policy.
- **Ripristino/limite:** backup `.bak` automatico; nessun rollback di servizio → ripristino manuale.
- **Rischio:** alto.

### L. Dispositivo multi-funzione tramite `semantic_devices.yaml`
- **Situazione:** un dispositivo con più funzioni è gestito male.
- **Dove andare:** Compatibilità Alexa.
- **Prima azione sicura:** audit dispositivi complessi + modello semantico.
- **Report/risultato atteso:** ricostruzione delle funzioni.
- **Eventuale correzione:** wizard funzione principale → applica policy semantica (scrive `semantic_devices.yaml`).
- **Come verificare:** rivedi il modello semantico.
- **Ripristino/limite:** backup `.bak`; **niente hash** per questo servizio; nessun rollback di servizio.
- **Rischio:** alto.

### M. AMP richiede nuova autenticazione
- **Situazione:** la sessione Alexa non è più valida.
- **Cosa significa:** il problema è in AMP, non in ASM.
- **Dove andare:** Stato (per confermare), poi AMP.
- **Prima azione sicura:** controlla la sessione Alexa.
- **Report/risultato atteso:** sessione non valida.
- **Eventuale correzione:** ri-autentica AMP (fuori da ASM).
- **Come verificare:** ricontrolla la sessione in ASM.
- **Ripristino/limite:** nessuna mutazione lato ASM.
- **Rischio:** basso (lato ASM).

### N. Report vecchi o eccessivi
- **Situazione:** troppi report accumulati.
- **Dove andare:** Storico.
- **Prima azione sicura:** pulizia report **in prova a vuoto**.
- **Report/risultato atteso:** elenco di ciò che verrebbe eliminato.
- **Eventuale correzione:** conferma la pulizia (`execute`+`confirm`).
- **Come verificare:** l'elenco report è ridotto come atteso.
- **Ripristino/limite:** **cancellazione definitiva, nessun rollback.**
- **Rischio:** alto (in esecuzione reale).

### O. Azione rifiutata o bloccata
- **Situazione:** un'azione risulta "bloccata".
- **Cosa significa probabilmente:** hai chiesto `execute` senza `confirm`, o un percorso file non consentito.
- **Dove andare:** Applica.
- **Prima azione sicura:** rileggi il report e le azioni "bloccate".
- **Report/risultato atteso:** motivo del blocco.
- **Eventuale correzione:** fornisci la conferma richiesta, o correggi il percorso/parametro.
- **Come verificare:** ripeti in prova a vuoto.
- **Ripristino/limite:** nessuna mutazione avvenuta (per questo è "bloccata").
- **Rischio:** basso.

### P. Source hash non corrispondente
- **Situazione:** un'applicazione viene rifiutata per hash non corrispondente.
- **Cosa significa.** Il report scelto da `apply_policy`, `apply_alexa_yaml_plan` o `apply_repair_plan` non corrisponde all'impronta fornita. L'API REST di HA risponde con HTTP 400.
- **Dove andare:** Applica.
- **Prima azione sicura.** Controlla il percorso del report e ripeti l'anteprima.
- **Verifica.** Rivedi le azioni e i destinatari, poi approva il piano solo se corrisponde alla tua scelta.
- **Eventuale correzione.** Usa l'impronta del report sorgente appena approvato.
- **Ripristino/limite:** nessuna mutazione avvenuta finché l'hash non combacia.
- **Rischio:** basso (il controllo ti protegge).

### Q. Modifica applicata con risultato inatteso
- **Situazione:** hai applicato qualcosa ma il risultato non è quello atteso.
- **Dove andare:** Applica/Storico.
- **Prima azione sicura:** apri il **report di applicazione** e leggi cosa è stato eseguito.
- **Report/risultato atteso:** esito per singola azione.
- **Eventuale correzione.** Per una modifica singola prepara l’azione inversa. Se hai eseguito un piano con azioni reversibili, controlla l’anteprima del ripristino (§16).
- **Come verificare:** ri-esegui l'audit della superficie toccata.
- **Ripristino/limite:** dipende dal tipo di azione (rinomina/appartenenza reversibili; eliminazioni no).
- **Rischio:** alto.

### R. Eliminazione endpoint/gruppo eseguita per errore
- **Situazione:** hai eliminato un dispositivo o un gruppo Alexa.
- **Cosa significa:** operazione **irreversibile** dallo strumento.
- **Dove andare:** —
- **Prima azione sicura:** fermati; non insistere.
- **Report/risultato atteso:** report di eliminazione.
- **Eventuale correzione:** **nessun rollback e nessuna ricreazione automatica** (né ASM né AMP la offrono). Un **gruppo** eliminato va ricreato tramite l'**interfaccia di gestione Alexa**; un **endpoint** eliminato va recuperato **ripristinando/riabilitando l'integrazione o lo skill/dispositivo di origine** che lo espone, poi eseguendo una discovery dove opportuno.
- **Come verificare:** aggiorna l'inventario.
- **Ripristino/limite:** **irreversibile dallo strumento.**
- **Rischio:** massimo.

### S. Discovery Amazon vs esposizione `alexa.yaml`
- **Situazione:** non sai se "cercare i dispositivi in Amazon" o "sistemare `alexa.yaml`".
- **Cosa significa:** sono due cose diverse (vedi §13).
- **Dove andare:** Inventario (discovery) vs Voce/YAML (esposizione).
- **Prima azione sicura:** parti sempre da audit/consultazione.
- **Report/risultato atteso:** capisci quale delle due superfici è il problema.
- **Eventuale correzione:** discovery (irreversibile) **oppure** piano `alexa.yaml` (con backup).
- **Come verificare:** drift post-discovery o audit esposizione.
- **Ripristino/limite:** discovery non annullabile; `alexa.yaml` ripristinabile dal `.bak`.
- **Rischio:** medio/alto.

### T. Problema Alexa vs problema Home Assistant
- **Situazione:** non sai se il problema è lato Alexa o lato HA.
- **Prima azione sicura:** audit Alexa↔HA per localizzare la discrepanza.
- **Report/risultato atteso:** indicazione di dove diverge.
- **Eventuale correzione:** se è HA (aree), usa i suggerimenti di area; se è Alexa (stanze/nomi), usa le viste Stanze/Voce.
- **Come verificare:** ripeti l'audit.
- **Ripristino/limite:** le mutazioni HA (aree) sono reversibili; per Alexa dipende dall'azione.
- **Rischio:** medio.

---

## 11. Quattro workflow guidati completi

Ogni workflow parte da operazioni di lettura, crea un report/anteprima, prevede un **punto di revisione esplicito** e **si ferma prima della mutazione** salvo tua decisione deliberata.

### Workflow 1 — "Ho aggiunto un dispositivo e voglio controllare che sia gestito correttamente"
1. **Osserva:** apri Stato, controlla la sessione Alexa.
2. **Leggi:** aggiorna l'inventario (report `inventory_*.json`).
3. **Confronta:** genera il drift post-discovery per vedere cosa è cambiato.
4. **Verifica prontezza:** esegui la verifica di prontezza vocale.
5. **Punto di revisione.** Il dispositivo compare? Ha una stanza? Il nome è chiaro?
6. **Solo se serve** e deliberatamente: correggi (stanza o nome) partendo sempre da un'anteprima.
7. **Dopo l'applicazione:** ripeti audit/prontezza sulla parte toccata.
8. **Limiti di rollback:** rinomina e appartenenza sono reversibili; una discovery Amazon no.

### Workflow 2 — "Alexa e Home Assistant non concordano sulla stanza"
1. **Osserva:** audit Alexa↔HA.
2. **Localizza:** capisci se la stanza sbagliata è lato **Alexa** o l'area lato **HA**.
3. **Prepara:** genera il piano adatto in anteprima (piano stanze Alexa **oppure** suggerimenti aree HA).
4. **Punto di revisione.** Distingui le azioni sicure da quelle da verificare o bloccate.
5. **Applica solo il bersaglio giusto:** `sync_rooms_from_ha_areas` cambia **Alexa** (appartenenza gruppi); i suggerimenti di area cambiano **HA**. Non confonderli.
6. **Verifica:** elenco stanze (per Alexa) o area dell'entità (per HA).
7. **Limiti di rollback:** l'appartenenza gruppi ADD/REMOVE è reversibile ma per il sync stanze usa la **ri-sincronizzazione inversa manuale** (§12); le aree HA sono riassegnabili.

### Workflow 3 — "Il pannello segnala problemi nei comandi vocali"
1. **Osserva:** Stato → prontezza vocale.
2. **Leggi:** report comandi vocali e superfici raggiungibili.
3. **Capisci la causa:** nome ambiguo? doppione? dispositivo senza stanza? esposizione mancante?
4. **Punto di revisione.** Anche con una sessione valida, nomi simili possono rendere ambiguo il comando.
5. **Prepara la correzione:** rinomina consigliata (anteprima) o piano esposizione.
6. **Applica** solo dopo revisione.
7. **Verifica:** ripeti la verifica di prontezza.
8. **Limiti di rollback:** rinomina reversibile; scrittura `alexa.yaml` ripristinabile solo dal `.bak`.

### Workflow 4 — "Voglio fare pulizia dei report senza cancellare nulla per errore"
1. **Osserva:** apri Storico, guarda quanti report ci sono.
2. **Prova a vuoto:** esegui la pulizia report **senza** esecuzione reale.
3. **Punto di revisione.** Controlla quali report verrebbero eliminati e quanti resterebbero sul disco.
4. **Decidi:** procedi solo se l'elenco è quello che vuoi davvero eliminare.
5. **Esegui:** conferma (`execute`+`confirm`).
6. **Verifica:** l'elenco è ridotto come previsto.
7. **Limiti di rollback:** **la cancellazione è definitiva, non c'è rollback.** In caso di dubbio, non eseguire.

---

## 12. Stanze Alexa e aree Home Assistant

Prima di sincronizzare, scegli quale sistema contiene le assegnazioni corrette.

- **`sync_rooms_from_ha_areas`** modifica **Alexa**: agisce **solo sull'appartenenza ai gruppi**, con operazioni di **aggiunta (ADD)** e **rimozione (REMOVE)** dei membri. **Non** crea gruppi, **non** li rinomina, **non** li elimina.
- **`apply_ha_area_suggestions`** modifica **Home Assistant**: cambia l'**area assegnata alle entità** nel registro di HA. Non tocca Alexa.

**Se più aree corrispondono alla stessa stanza**, verifica `room_name_map`.
Il piano di riparazione propone un’area HA soltanto se individua una sola
area candidata. Controlla anche i gruppi che si distinguono solo per spazi
o maiuscole. Correggi le ambiguità e rigenera il piano.

**Se il piano propone due correzioni opposte per la stessa entità**, scegli
una sola direzione. In `apply_repair_plan` usa `sections: [room_membership]`
per cambiare le stanze Alexa oppure `sections: [ha_area_suggestions]` per
cambiare l’area in HA. Rigenera i piani precedenti e rivedi l’anteprima.
Prima di rimuovere l’assegnazione iniziale verifica che il dispositivo
compaia nella stanza di destinazione.

> ⚠️ **Recupero.** Per annullare una sincronizzazione delle stanze, prepara manualmente le operazioni inverse. Se hai modificato l’area di un’entità in HA, verifica il ripristino dal report di esecuzione (§16).

---

## 13. Esposizione, discovery e voce

Prima di intervenire, distingui queste cinque operazioni.

- **Aggiornare l'inventario** — rilettura della fotografia Alexa. È una lettura (con report). Non cambia nulla.
- **Discovery Amazon (`start_discovery`)** chiede ad Amazon di cercare dispositivi tramite la skill indicata. Inserisci lo Skill ID anche per simulare la richiesta. L’esecuzione richiede `execute` e `confirm` ed è irreversibile.
- **Esposizione via `alexa.yaml`** — decide *quali* dispositivi Alexa vede, tramite un **file locale protetto**. Modificabile con anteprima, piano e applicazione (con backup `.bak`).
- **Prontezza vocale** individua nomi ambigui e possibili problemi di assegnazione. Per controllare come risponde un Echo, pronuncia il comando separatamente.
- **Anteprima di compatibilità nativa** — simula come i dispositivi apparirebbero/risponderebbero via bridge nativo, **senza inviare comandi reali**.

Due verità utili:
- **Una sessione sana non garantisce una buona prontezza vocale.** Puoi essere connesso e avere comunque nomi ambigui o dispositivi non raggiungibili a voce.
- **Un inventario corretto non garantisce un'esposizione corretta.** Alexa può "vedere" i dispositivi nell'inventario ma esporli male a causa di `alexa.yaml`.

---

## 14. File di configurazione e policy

| File | Scopo | Necessario? | Editor tipico | ASM lo scrive? | Backup | Impronta | Rollback/recupero | Verifica |
|---|---|---|---|---|---|---|---|---|
| `alexa.yaml` | Esposizione della skill ad Alexa | Opzionale | Voce/YAML | Sì (`apply_alexa_yaml_plan`) | Se esiste | Opzionale | Nessun rollback di servizio → ripristino manuale dal `.bak` | Audit esposizione |
| `ignore.yaml` | Regole di esclusione (cosa ignorare) | Opzionale | Voce/YAML o Strumenti | Sì (`apply_policy`) | Se esiste | Opzionale | Ripristino manuale dal `.bak` | Valida policy |
| `semantic_devices.yaml` | Dispositivi composti | Opzionale | Compatibilità Alexa | Sì (`apply_semantic_policy`) | Se esiste | **No** | Ripristino manuale dal `.bak` | Valida policy semantica |
| `output_dir` | Cartella dei report (relativa a `<config>`) | Opzionale | Config-flow / Configura | No (vi scrive i report) | — | — | — | Verifica presenza report |
| `room_name_map` | Mappa **nome area HA → nome stanza Alexa** | Opzionale | Config-flow (JSON) | No | — | — | — | Audit stanze |

> Usa il valore predefinito di `output_dir` (`alexa_surface_manager`). Se la tua installazione ne usa un altro per motivi storici, tienine conto ma non cambiarlo senza necessità.

---

## 15. Applicare una modifica in sicurezza

Lista di controllo rigorosa. Non saltare passaggi.

1. **Report fresco:** rigenera il report/audit pertinente (dati vecchi = decisioni sbagliate).
2. **Ispeziona il bersaglio esatto:** capisci se cambierai **Alexa**, **Home Assistant** o un **file protetto**.
3. **Genera l'anteprima (dry-run):** produci il piano senza eseguire.
4. **Rivedi le azioni:** leggi le azioni sicure, quelle da verificare e quelle **bloccate**.
5. **Conserva l'impronta del report sorgente** per `apply_policy`, `apply_alexa_yaml_plan` e `apply_repair_plan` (§6).
6. **Fai il backup** del file/stato rilevante (oltre al `.bak` automatico dei writer protetti).
7. **Esegui solo il piano approvato:** `execute` (e `confirm`/`EXECUTE` dove richiesto).
8. **Verifica la superficie toccata:** l'audit giusto per ciò che hai cambiato (non solo la sessione).
9. **Conserva il report di esecuzione:** ti serve per un eventuale rollback o analisi.
10. **Rollback/recupero solo dove supportato** (vedi §16).

Distingui i tipi di modifica: **rinomina / appartenenza gruppi** (reversibili, spesso solo `execute`), **scrittura file protetti** (backup `.bak`, no rollback di servizio), **eliminazioni** (irreversibili, `execute`+`confirm`), **discovery** (irreversibile, lato Amazon), **mutazioni aree HA** (reversibili).

---

## 16. Ripristino e irreversibilità

**Reversibile o parzialmente reversibile:**
- rinomina di endpoint / gruppo;
- appartenenza a un gruppo (aggiunta/rimozione);
- assegnazione area in Home Assistant;
- alcune azioni dei piani di riparazione/autofix (quelle di rinomina/appartenenza).

**Singole modifiche dalla coda.** Per tornare al nome precedente o ripristinare
una stanza, aggiorna l’elenco, prepara l’operazione inversa e rivedi la nuova
anteprima. I report delle singole azioni della coda non consentono il ripristino
tramite `rollback_apply_report`.

**Ripristino manuale dei file protetti**

Per `apply_alexa_yaml_plan`, `apply_policy` e `apply_semantic_policy` cerca `backup_path` nel report di esecuzione. Se il file esisteva, conserva la versione attuale e copia il backup al posto del file modificato. Se il file è stato creato da zero, manca una versione precedente da ripristinare.

**Non reversibile — nessun recupero automatico né dal `.bak`:**
- `delete_endpoint` — eliminazione dispositivo Alexa;
- `delete_group` — eliminazione gruppo Alexa;
- `prune_reports` — cancellazione dei report;
- `start_discovery` — discovery Amazon.

Per ripristinare l'area di un'entità, seleziona il report di esecuzione di `apply_ha_area_suggestions`. Verifica l'entità e l'area precedente nell'anteprima prima di approvare il ripristino. Poi controlla l'area in HA.

> ⚠️ **`rollback_apply_report` — leggere con attenzione.**
> - Il gate dell'handler è **solo `execute`**: **non** c'è `confirm`, né nello schema né nel codice.
> - Dal **pannello è forzato a prova a vuoto**: per eseguirlo davvero serve una **chiamata di servizio diretta** con `execute: true`.
> - Ripristina **solo** le azioni che nel report originale risultano eseguite con successo (`EXECUTED`+ok); le altre vengono saltate.
> - **Non ricrea eliminazioni:** dispositivi o gruppi cancellati non tornano.
> Usalo consapevolmente: è uno strumento di ripristino mirato, non un "annulla tutto".

---

## 17. Report e storico

- **Famiglie di report:** *audit* (verifiche), *anteprima/staging* (piani ed editor), *applicazione* (esiti di esecuzione), *rollback* (esiti di ripristino).
- **Nomi e date:** i report hanno nomi con prefisso per tipo e un riferimento temporale (es. un file di inventario con marca temporale). Non memorizzare i nomi esatti: consultali dallo Storico.
- **Freschezza:** prima di decidere, assicurati che il report sia recente; in caso di dubbio, rigenera.
- **Storico:** la vista Storico elenca e riepiloga i report disponibili.
- **Crescita dello spazio:** i report si accumulano; possono occupare spazio nel tempo.
- **Pulizia sicura:** esegui sempre `prune_reports` prima in **prova a vuoto**; l'esecuzione reale è **definitiva**.
- **Privacy:** i report contengono dati reali non mascherati. **Non pubblicarli**; redigi (oscura) tutto prima di condividere qualsiasi estratto.

---

## 18. Troubleshooting

1. **Pannello assente o HTTP 404** → controlla il tuo ruolo e verifica che ASM sia attivo (§2).
2. **Integrazione non caricata** → controlla i log di HA per l'avvio dell'integrazione; verifica che AMP sia presente.
3. **AMP in errore di setup** → risolvi prima AMP: ASM dipende da esso.
4. **Serve OTP / nuova autenticazione** → completa la ri-autenticazione in AMP, poi ricontrolla la sessione in ASM.
5. **Servizio assente** → verifica che ASM sia attivo e che il dominio sia `alexa_surface_manager`.
6. **Sensore non disponibile** → cerca il report in **Storico**. Se manca, esegui il controllo che lo genera (§9).
7. **Report vecchio** → rigenera prima di interpretarlo.
8. **Inventario parziale** → probabile sessione instabile o throttling: attendi e riprova; non applicare correzioni su dati parziali.
9. **Throttling di Amazon** → riduci la frequenza delle richieste, riprova più tardi.
10. **Azione rifiutata/bloccata** → mancava `confirm`, o un parametro non valido: rivedi e riprova in prova a vuoto.
11. **Hash non corrispondente** → controlla il report sorgente e rivedi l'anteprima (§10, caso P).
12. **Percorso protetto rifiutato** → stai puntando fuori dalla cartella consentita sotto `<config>`: correggi il percorso.
13. **Mutazione riuscita solo in parte** → apri il report di esecuzione, individua le azioni fallite, valuta rollback (dove reversibile) o recupero manuale.
14. **Vecchi ID dopo una migrazione di dominio** → possono restare entità diagnostiche orfane.
15. **Altre integrazioni in errore dopo un riavvio** → controlla nei log di HA se l'errore è legato ad ASM.

---

## 19. Privacy e sicurezza

**Chi può vedere cosa.** Quando ASM è attivo, la pagina HTML del pannello può caricarsi senza autenticazione. Solo gli amministratori possono accedere ai dati e alle azioni del pannello. Anche gli utenti ordinari di HA possono leggere gli stati delle 19 entità diagnostiche. ASM non aggiunge agli stati attributi con i percorsi dei report.

Prima di condividere un estratto di report o log, oscura i dati sensibili.
- **nomi dei dispositivi**, **stanze**, **metadati a livello di account**;
- **identificatori di endpoint** e **ID entità**;
- **percorsi dei report**;
- eventuali **payload Alexa grezzi**.

Regole:
- **Non pubblicare report grezzi.**
- **Redigi (oscura) tutto** prima di aprire una issue su GitHub.
- **L'API REST di Home Assistant non ha bisogno di esposizione pubblica**: l'amministrazione va fatta tramite un endpoint interno e affidabile.
- **Non incollare mai token, cookie o dati di sessione** in prompt, documenti o issue.

ASM riutilizza la sessione di AMP senza modificarne i file. Nei log oscura i campi noti che contengono credenziali o dati di sessione. **Controlla sempre gli estratti prima di condividerli.**

---

## 20. Limitazioni note

- **API Amazon private e non documentate:** possono cambiare o rompersi senza preavviso.
- **Dipendenza obbligatoria da Alexa Media Player.**
- **Possibile "drift" lato Amazon:** ciò che oggi funziona può cambiare.
- **Nessuna garanzia di compatibilità permanente.**
- **Installazione su una seconda istanza.** Con Home Assistant OS 18.4, Core 2026.12.2 e AMP 5.24.1 sono stati verificati i ruoli, le opzioni e la gestione dell’integrazione con e senza autenticazione. Con la sessione attiva è stato letto l’inventario Alexa.
- **Modifiche su Alexa.** Le prove hanno usato gruppi temporanei e un dispositivo virtuale. Sono stati verificati i cambi di nome, l’aggiunta, lo spostamento e la rimozione dalle stanze. Dopo la pulizia tre letture hanno confermato il ripristino del catalogo iniziale.
- **Inventari estesi.** Le prove su più pagine da 250 righe hanno usato dati simulati. Il catalogo autenticato occupava una sola pagina dell’API e più pagine da 50 risultati nel pannello.
- **Voce e dispositivi fisici.** Le verifiche del catalogo non attestano la risposta di un Echo, l’adozione tramite discovery o l’azionamento di una luce Matter.
- **Setup multi-account e regioni Amazon non verificati.**
- **Fuori ambito:** onboarding di un account Amazon, configurazione HAASKA/skill/AWS.
- **Nessun rollback universale:** eliminazioni, pulizia report e discovery sono irreversibili.
- **Nessuna migrazione automatica** da un eventuale dominio interno precedente.

---

## 21. Glossario

| Termine (manuale) | Termine interno/inglese | Significato conciso | Conseguenza pratica |
|---|---|---|---|
| Superficie Alexa | Alexa surface | Ciò che Amazon espone del tuo account | È l'oggetto di lavoro di ASM |
| Inventario | inventory | Fotografia di endpoint/stanze/associazioni | Aggiornalo prima di decidere |
| Verifica | audit | Confronto tra due realtà | Segnala, non cambia |
| Rilievo | finding | Singolo problema individuato | Va valutato, non applica nulla |
| Anteprima | preview / dry-run | Prova a vuoto di una modifica | Nessun effetto reale |
| Artefatto di staging | staging artifact | File di lavoro che prepara una modifica | Non è ancora una modifica |
| Applica | apply / execute | Esecuzione reale | Richiede gate; può essere irreversibile |
| Conferma | confirm | Secondo consenso richiesto da alcuni servizi | Non tutti i servizi lo richiedono |
| Impronta report | source hash | Controllo del piano approvato in tre servizi | Obbligatoria per eseguire `physical_changes` |
| Copia di sicurezza | `.bak` backup | Copia automatica prima di sovrascrivere | Serve per il ripristino manuale |
| Ripristino | rollback | Annullamento di un'azione | Limitato, non universale |
| File protetto | protected file | `alexa.yaml`/`ignore.yaml`/`semantic_devices.yaml` | Scrittura controllata con backup |
| Prontezza vocale | voice readiness | Idoneità ai comandi vocali | Indipendente dalla salute sessione |

---

## 22. Scheda rapida

**Primi controlli in Strumenti avanzati**
1. Verifica la sessione Alexa.
2. Aggiorna l'elenco dispositivi.
3. Apri **Prossime azioni consigliate** e rivedi le proposte.

**Flusso sicuro:** inventario → audit → anteprima → revisione → applica (con conferma) → verifica → (rollback se supportato).

**Lista di controllo per una mutazione:** report fresco → bersaglio esatto → anteprima → rivedi bloccati → cattura hash (dove c'è) → backup → esegui solo l'approvato → verifica la superficie → conserva il report → rollback solo se supportato.

**Azioni irreversibili (nessun recupero automatico):** `delete_endpoint`, `delete_group`, `prune_reports`, `start_discovery`.

**Recupero dei file.** Se il file esisteva, usa la copia indicata in `backup_path` dal report di `apply_alexa_yaml_plan`, `apply_policy` o `apply_semantic_policy`.

**File protetti.** Prima di modificare `alexa.yaml`, `ignore.yaml` o `semantic_devices.yaml`, verifica il tuo backup. ASM crea una copia solo se sovrascrive un file esistente.

**Se AMP fallisce:** il problema è a monte → ri-autentica in AMP, poi ricontrolla la sessione in ASM.

**Condizioni di stop d'emergenza:** inventario parziale, throttling, risultato di un'applicazione inatteso → **fermati, non insistere**, leggi il report, valuta il recupero.

**Dove vivono i report:** sotto `<config>/<output_dir>/` (predefinito `alexa_surface_manager`), in locale. Non condividerli grezzi.

---

*Fine del manuale operativo. Vedi il [riferimento dei servizi](RIFERIMENTO_SERVIZI_IT.md) per i 59 servizi per l’utente e il controller interno.*
