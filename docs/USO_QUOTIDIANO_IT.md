# Usare Alexa Surface Manager

Prima installazione? Segui il [manuale](MANUALE_UTENTE_IT.md#installazione-con-marketplace)
per scegliere tra Marketplace e ZIP e verificare la versione installata.

ASM aiuta a confrontare ciò che esiste in Home Assistant con ciò che Alexa
conosce, individuare una differenza e preparare una correzione. Il punto di
partenza è **Panoramica**. Il catalogo dei servizi serve per gli interventi
avanzati e non è una lista di operazioni da eseguire tutte.

Questa guida si riferisce al candidato beta. Il catalogo presenta 59 servizi.
Il sessantesimo, `control_master_light`, è riservato ai template delle luci
composte. Controlla la versione del codice prima di seguire la guida.

## Al primo avvio

Esegui **Verifica sessione Alexa**. Il sensore della sessione può già mostrare
`ok` oppure `error` prima del primo piano di riparazione. Se manca un dato,
il relativo sensore resta indisponibile. Un conteggio pari a zero è valido.
Gli utenti che possono leggere le entità vedono stati e conteggi. Percorsi
e dettagli dei report restano consultabili nel pannello amministrativo.

Salvando le opzioni, ASM si ricarica. Dopo un cambio di cartella o di mappa
delle stanze ricontrolla le proposte e genera una nuova anteprima. I report
esistenti restano nella cartella originale.

Se disabiliti o rimuovi l'ultima configurazione, i servizi e il pannello
scompaiono subito. Se restano attivi, verifica se hai dichiarato ASM anche in
`configuration.yaml`. Puoi aggiungere di nuovo l'integrazione senza riavviare HA.

## Rinominare o spostare un dispositivo

Apri **Risolvi → Gestisci un dispositivo Alexa**. Premi **Aggiorna elenco**,
cerca per nome o stanza e scegli il dispositivo. Verifica le stanze attuali.

La ricerca copre tutte le pagine. Puoi incollare l’ID completo dell’entità
HA o cercare per alias e produttore. Se vedi due nomi uguali, seleziona
**Solo nomi duplicati** e confronta le entità e le stanze. Rinomina solo
la voce che riconosci. Se è disabilitata, distingui i nomi nell’app Alexa
e aggiorna l’elenco. Vedi la [guida ai duplicati](VERIFICA_PANNELLO_IT.md#fase-14h).

| Obiettivo | Operazione |
|---|---|
| Cambiare il nome che usa Alexa | **Rinomina su Alexa**. Scrivi un nome libero. |
| Aggiungere una stanza mantenendo le altre | **Aggiungi a una stanza**. Scegli la destinazione. |
| Trasferire il dispositivo | **Sposta in un’altra stanza**. Scegli la partenza e la destinazione. |
| Togliere una sola assegnazione | **Rimuovi da una stanza**. Il dispositivo resta nel catalogo Alexa. |

Con **Prepara la modifica** passi alla coda. Verifica i nomi, premi
**Anteprima coda** e controlla le due righe in caso di spostamento.
Per procedere apri i controlli, scrivi `EXECUTE` e conferma la lista.
Puoi annullare prima della conferma finale. **Svuota coda** scarta la proposta.

Attendi **Verificato su Alexa**. In caso di dubbio premi **Torna ai dispositivi**
e **Aggiorna elenco**. Se il dispositivo compare in entrambe le stanze,
verifica la destinazione prima di togliere la vecchia assegnazione.
Le aree HA e gli ID delle entità restano invariati.

## Un percorso per un problema

Se manca `alexa.yaml` puoi comunque controllare inventario e stanze.
L'analisi segnala le fonti facoltative assenti. Il primo confronto richiede
due inventari. Un file presente e illeggibile richiede invece una correzione.

1. **Aggiorna analisi.** Rigenera il percorso completo di controllo. Legge
   lo stato e scrive report locali; non accende dispositivi e non applica
   correzioni alle stanze, alle policy o all'esposizione.
2. **Cerca un dispositivo o scegli un problema.** La lista raggruppa le
   osservazioni per oggetto. Un dispositivo può avere più osservazioni:
   il numero di righe tecniche non è il numero di dispositivi guasti.
3. **Leggi causa, effetto e fonte.** Controlla il dispositivo interessato,
   la data del report, la stanza o il file che verrebbero modificati e i
   prerequisiti. Una proposta vecchia richiede una nuova analisi.
4. **Genera un'anteprima e rivedila.** Solo in seguito passa al percorso di
   conferma. Aprire una proposta o generare un'anteprima non applica la
   modifica. Dopo un'applicazione aggiorna l'inventario e controlla il risultato.

Se non c'è un'azione disponibile, leggi il motivo: il report potrebbe essere
vecchio, mancare un dato necessario, contenere un errore o descrivere un
intervento che il pannello non sa applicare. Non basta ripetere la discovery.

## Capire quale problema si sta guardando

| Osservazione | Significato e verifica utile |
|---|---|
| Entità non trovata in Home Assistant | Il riferimento non esiste nell'analisi HA corrente. Verifica eventuale rinomina o rimozione prima di eliminare una voce di configurazione. |
| Dispositivo assente dall'inventario Alexa | HA può conoscere l'entità, ma il relativo endpoint non è stato osservato in Alexa. Esposizione, supporto della skill e adozione sono verifiche distinte. |
| Dispositivo senza stanza Alexa | Puoi scegliere la stanza direttamente. Per un suggerimento automatico servono un'area HA e una corrispondenza non ambigua. |
| Stanza diversa dall'area HA | I due sistemi hanno assegnazioni differenti. Decidi quale sia quella desiderata; la differenza può essere intenzionale. |
| Ultimo tentativo fallito | Quell'operazione è fallita. Il dispositivo può essere stato sistemato successivamente con un altro percorso: controlla l'inventario corrente. |

Un nome simile non prova che due endpoint rappresentino lo stesso oggetto.
Prima di rinominare o rimuovere, considera gruppi, routine e vecchi riferimenti.

Con l'aggiornamento ASM-011, i conteggi descrivono problemi attuali distinti
per oggetto e causa. Le fonti ripetute restano nei dettagli della stessa
segnalazione. **Informazioni** raccoglie, per esempio, dispositivi esterni
senza stanza e percorsi sovrapposti di gruppi che contengono altre stanze;
**Storico** conserva gli esiti delle operazioni precedenti con la loro data.
Una sovrapposizione strutturale, da sola, non dimostra un comando fallito.
Fonti mancanti, vecchie o incomplete rimangono visibili: un totale pari a zero
con analisi incompleta non certifica l'assenza di problemi. Una lista tagliata
nel pannello conserva il totale e segnala che sono visibili soltanto parte
delle evidenze.

## Scegliere che cosa esporre

Quando Home Assistant gestisce automazioni e logica, Alexa può limitarsi ai
comandi vocali utili e alle risposte o agli annunci richiesti da HA. Non serve
esporre ogni entità. Contatti, presenza e fumo possono restare in HA; un annuncio
su Echo non richiede che il sensore sia adottato nel catalogo Alexa.

Le entità del dominio `person` non hanno un adattatore nell'integrazione
Alexa Smart Home di HA verificata in questo progetto. Assegnare loro una
categoria di visualizzazione non aggiunge quel supporto. Se vengono escluse
dall'esposizione, devono continuare a esistere e funzionare in HA. Una rimozione
da YAML, il caricamento del filtro nel runtime e l'eventuale eliminazione dal
catalogo Amazon sono tre verifiche separate.

## Risolvi: comandi vocali ed esito della ricerca

In **Comandi vocali**, le frasi con avvisi sono analisi teoriche dei dispositivi
e delle appartenenze alle stanze. Il badge **SIMULAZIONE** significa che ASM
non ha pronunciato la frase né azionato i dispositivi. Una stessa assegnazione
mancante può interessare più frasi: controlla gli oggetti indicati prima di
modificare una stanza.

Un gruppo HA già presente nella stanza può rappresentare i suoi componenti:
non occorre aggiungerli automaticamente uno per uno. Il report verifica le
relazioni dichiarate in HA e distingue questa copertura dallo stato dei
destinatari. **Indisponibile** segnala lo stato `unavailable` osservato in HA;
**stato non noto** richiede una verifica ulteriore. Un gruppo correttamente
assegnato può comunque non funzionare se i dispositivi sottostanti sono offline.

L'**esito della ricerca dispositivi** descrive un'operazione separata. Il vecchio
termine tecnico “post-discovery drift” indicava il confronto dell'inventario
dopo una ricerca, non un dispositivo. Un tentativo fallito rimane tale anche
se l'inventario è stato corretto successivamente con un altro metodo.

**Apri esito della ricerca** mostra il report pertinente.
**Ricalcola esito dai report** rilegge i file già presenti: non avvia una nuova
ricerca Amazon, non aggiorna l'inventario e non applica correzioni. Un nuovo
report che conferma il vecchio fallimento è un ricalcolo riuscito, non una
ricerca riuscita.

Le simulazioni del bridge nativo, le attività di sviluppo e i riepiloghi già
rappresentati da altre schede restano consultabili negli strumenti avanzati;
non devono essere contati come guasti ai comandi vocali.

## Che cosa dimostra una verifica

La sezione sulle funzionalità mostra gli esiti disponibili con data e limite
della verifica. I report oltre 24 ore vengono indicati come da aggiornare;
anche un report recente resta una fotografia.

| Esito nel pannello | Che cosa puoi concludere |
|---|---|
| Sessione valida al controllo | Il controllo della sessione è riuscito in quel momento. Non prova il funzionamento di un comando vocale. |
| Fotografia o analisi disponibile | Sono stati acquisiti o analizzati dati. I risultati possono contenere problemi. |
| Anteprima disponibile | È stata prodotta una proposta senza applicarla. |
| Applicazione registrata | Esiste un report di esecuzione. Rileggi inventario e stato per verificare l'effetto attuale. |
| Solo simulazione | Il progetto ha elaborato un esempio di comando o compatibilità. Non è stato comandato un dispositivo reale. |
| Adozione non verificata | La richiesta di discovery, anche se accettata, non dimostra la comparsa dell'endpoint in Alexa. |
| Non verificata / da verificare di nuovo | Mancano evidenze sufficienti o abbastanza recenti. |

Le verifiche automatiche locali proteggono il codice da regressioni; i report
di un'installazione descrivono quello specifico ambiente. Nessuna delle due
fonti, da sola, certifica tutte le 60 funzioni o tutti i comandi vocali.

## Limiti ancora aperti

- La ricerca dei dispositivi usa un’interfaccia privata di Amazon. Verifica
  l’adozione con un nuovo inventario dopo ogni tentativo.
- Con una skill configurata è disponibile anche l’invio mirato di un evento
  `AddOrUpdateReport`. La ricezione dell’evento non dimostra l’adozione.
- Prima della beta consulta la [revisione del pannello](VERIFICA_PANNELLO_IT.md).
  La coda conserva la selezione. Dopo un ricaricamento ripeti l'anteprima.
- Proposte di area diventate obsolete, nomi di area ambigui e alcuni passaggi
  della pianificazione dei dispositivi senza stanza richiedono ancora correzioni.
- Le funzioni del bridge nativo producono anteprime e simulazioni; non sono
  una prova di controllo vocale effettivo.

Lo stato preciso dei difetti e delle verifiche è in
[AI_HANDOFF.md](AI_HANDOFF.md). Per gli interventi avanzati consulta
[il manuale](MANUALE_UTENTE_IT.md) e
[il riferimento dei servizi](RIFERIMENTO_SERVIZI_IT.md), disponibili anche in
[PDF utente](pdf/Manuale_Utente_Alexa_Surface_Manager_IT.pdf) e
[PDF servizi](pdf/Riferimento_Servizi_Alexa_Surface_Manager_IT.pdf).

## Come confermare una proposta

1. In **Risolvi** apri la proposta e verifica l'oggetto in **Piani operativi**.
   La coda permette di rinominare dispositivi o gruppi e di aggiungere o
   rimuovere un dispositivo da un gruppo.
2. Con **Vai alla coda** rivedi tutta la selezione. Premi **Anteprima coda**.
   Se il piano ha più di 24 ore, aggiorna prima l'analisi.
3. Per applicare la modifica digita `EXECUTE` entro cinque minuti e conferma.
   L'anteprima vale una volta sola. Dopo un ricaricamento o una modifica
   dell'account, del piano o del destinatario, ripeti l'anteprima.
4. Aggiorna l'inventario. Se l'esito è incerto verifica il destinatario prima
   di riprovare. Per un eventuale ripristino seleziona il report corretto e
   controlla quali azioni inverse sono disponibili.

Per i file YAML usa il servizio HA dedicato. L'eventuale impronta del file
va nei dati del servizio. Il campo di conferma della coda accetta solo `EXECUTE`.

## Come preparare una luce composta

1. In **Strumenti avanzati** cerca **Crea una luce composta** e premi
   **Scegli le entità**. Indica il relè, la lampadina e un nuovo identificativo
   per la luce unica.
2. Scegli **Standard con script HA** se hai predisposto gli script. Per una
   lampadina Matter registrata puoi usare **Matter con verifica dei comandi**
   (`verified_matter`).
3. Lascia vuote le funzioni per il rilevamento automatico. Per il bianco
   regolabile seleziona luminosità e temperatura. Aggiungi il colore solo
   se la lampadina lo supporta.
4. Premi **Genera anteprima YAML** e controlla i tre frammenti per la luce,
   la relazione fra le entità e l'esposizione ad Alexa. Il wizard genera un
   piano locale. L'installazione richiede un intervento manuale.

### Cosa verifica la modalità Matter

Il controllo della luce continua a passare da una sola entità: accensione,
luminosità, bianco e colore non richiedono nuovi pulsanti nel pannello.
La relazione fra master, relè e lampadina deve essere registrata nella policy
semantica e il template generato deve essere applicato prima dell'uso.

Dopo aver ridato alimentazione, il sistema verifica che la lampadina risponda
realmente. Se il colore riportato resta vecchio, rilegge i valori interessati.
Un errore resta un errore anche quando il master risulta acceso; uno spegnimento
ottenuto soltanto tagliando l'alimentazione conserva un avviso esplicito.
Gli altri dispositivi mantengono il comportamento precedente.
