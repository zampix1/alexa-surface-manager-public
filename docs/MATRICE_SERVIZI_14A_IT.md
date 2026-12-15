# Collaudo dei 60 servizi su Home Assistant · Fasi 14A–18B

**15 dicembre 2026 · Beta `0.1.0-beta.1` · Matrice cumulativa.**
HAOS 18.4, Core 2026.12.2 e Alexa Media Player (AMP) 5.24.1 con una sessione
autenticata. La prova in laboratorio ha confrontato i 53 file del pacchetto,
comprese le due icone. I cicli precedenti usavano 51 file.
La [fase 18B](#fase-18b) usa un’installazione separata con due luci fisiche.
La [fase 18A](#fase-18a) verifica il Marketplace e l’aggiornamento alla beta.
Le [fasi 14I–16](#beta-1) coprono luci composte, aree, voce e installazione.
La [fase 14H](#fase-14h) verifica gli inventari estesi, la ricerca e gli omonimi.
La [fase 14G](#fase-14g) verifica i comandi diretti dal modulo dispositivo.
La [fase 14F](#fase-14f) completa la verifica delle quattro azioni di coda su Alexa.
La [fase 14E](#fase-14e) verifica la proposta di rinomina dai pulsanti.
La [fase 14D](#fase-14d) documenta la scrittura su un gruppo Alexa vuoto.
La [fase 14C](#fase-14c) documenta il collaudo completo del 12 dicembre.
Il [confronto con la 14A](#rilievi)
riassume i sei casi riprodotti su `caf3278` e verificati dopo la correzione.

**Fase 14C · 60 servizi chiamati singolarmente.** 59 hanno prodotto un report JSON
distinto, verificato tramite evento, lettura del file e impronta SHA-256.
Il controller interno della luce composta ha segnalato il rifiuto tramite
evento. La sua anteprima positiva richiede una luce Matter registrata.
Per i 17 servizi con `execute` la prima prova ha usato `execute=false` e,
dove previsto, `confirm=false`. Sette sono poi stati eseguiti su dati locali
di prova. Nessuna attuazione fisica o prova a voce.
Le [prove sui pulsanti](MATRICE_COMANDI_IT.md) hanno un perimetro separato.

| Servizi con possibilità di esecuzione | Riscontro in anteprima nella 14C |
|---|---|
| 14 con una proposta concreta | 03, 07, 16, 20, 38, 40–43, 45–47, 50 e 58. Alcuni richiedevano dati sintetici. |
| 1 operazione saltata | 44 ha protetto il gruppo con membri. |
| 1 senza destinazioni valide | 48 non ha trovato corrispondenze nei registri locali. |
| 1 bloccato dai prerequisiti | 59 richiede una luce Matter registrata anche per l'anteprima. |

**Prima di applicare un piano** rigenera i report creati con la versione
precedente e verifica l'anteprima. In 13 e 57 è obbligatorio selezionare
almeno una proposta. In 20 `actions` è invece un filtro facoltativo.
Se manca o è vuoto, ASM usa le azioni sicure del piano. Il laboratorio
non replica i dispositivi della casa. Non usare un suo piano per ripulire
un account condiviso.

## Fase 18B

Su Core 2026.12.1 abbiamo usato due luci composte già configurate,
ciascuna con relè dedicato e lampadina Matter. I comandi sono passati
dalle luci template al servizio 59. Abbiamo confrontato eventi ASM,
stati HA, letture Matter e potenza sui due canali. Il controller iniziale
differiva dal sorgente della beta anche a parità di versione dichiarata.

| Prova iniziale | Riscontro |
|---|---|
| Avvio e ripristino | Entrambe hanno completato l’avvio da spente. Dopo lo spegnimento del relè e circa 11 s senza alimentazione, il comando con bianco a 4.000 K e livello 96 è riuscito in circa 9 e 11 s. |
| Luminosità e bianco | Entrambe hanno riportato i livelli 1 e 255. Per 2.700, 3.000, 4.000 e 5.500 K abbiamo letto rispettivamente 2.702, 3.003, 4.000 e 5.524 K. |
| Colore | Rosso RGB e verde HS confermati su entrambe. Al passaggio da bianco a blu RGB una sola luce ha restituito HTTP 500 con `color_verification_failed`. |
| Spegnimento | Entrambi i relè e le due luci composte risultavano spenti con 0 W sui canali al termine. |

Dei 26 comandi iniziali, 25 hanno restituito HTTP 200. Nel caso fallito
HA indicava già la tonalità corretta ma saturazione al 34,6%. Una lettura
indipendente dello stesso nodo, senza un nuovo comando, ha confermato il
100%. Riproducendo la sequenza registrata, il controller precedente ha
segnalato l’errore e il nuovo ha confermato il blu con due letture e una
sola scrittura. Il secondo controllo resta entro la finestra originale.

Abbiamo aggiornato il solo modulo di controllo e riavviato Core.
Abbiamo verificato le impronte del componente, il pacchetto YAML invariato
e la disponibilità degli stessi 60 servizi. Con `execute=false` e
`confirm=false` entrambe le anteprime del servizio 59 hanno restituito
HTTP 200 ed evento `preview`. Le anteprime sono escluse dal conteggio
dei comandi fisici.

Nella ripetizione sono riusciti 25 comandi su 26. Entrambi i passaggi
dal bianco al blu sono stati confermati da una lettura indipendente.
Su una luce, dopo il ritorno della corrente, HA riportava ancora il
livello 97 anziché 40. Il servizio ha segnalato `level_verification_failed`.
In quel momento mancava una seconda lettura indipendente, quindi non
sappiamo se il livello fosse rimasto invariato anche sulla lampadina.
Due ulteriori riaccensioni con la stessa richiesta hanno dato esito
positivo dopo 12,85 e 10,02 s, con verifica diretta del nodo in entrambi i casi.

Per questo il controllo di avvio, quando è richiesta la luminosità,
interroga insieme alimentazione e livello prima del comando. Se la prima
lettura di verifica riporta ancora un valore diverso, ASM può ripeterla
una volta entro la stessa finestra. Una discordanza persistente resta
un errore. Nessuna scrittura viene ripetuta automaticamente.

**Collaudo del controller `65289a0`.** Dopo l’aggiornamento del solo
controller e il riavvio di Core abbiamo ritrovato gli stessi 60 servizi,
con i due abbinamenti invariati. In entrambe le accensioni a freddo
la luce composta e la lampadina in HA hanno riportato il livello richiesto
di 40 su 255. La lettura diretta Matter ha restituito 41 in entrambi i
casi. I comandi si sono conclusi in 9,53 e 10,53 s. Questi tempi includono
le verifiche del controller, oltre alla riconnessione.

I 26 comandi finali, 13 per lampadina, hanno restituito HTTP 200 con
evento ASM coerente e senza avvisi. Le dieci letture dirette Matter
hanno confermato avvio a freddo, massimo, minimo, blu e ripristino
dopo il taglio dell’alimentazione. Per i livelli HA 255 e 1 abbiamo
letto rispettivamente 254 e 2 sul nodo. Al ripristino, entrambe le
luci hanno raggiunto il livello 96 con bianco a 4.000 K in circa 10 s.
Al termine entrambe le luci composte e i relè risultavano spenti con
0 W. Il dato della sola lampadina può persistere dopo il taglio della
corrente. Gli eventi di esito non indicano quante letture interne
siano state necessarie.

Queste prove misurano il riscontro dei dispositivi. Non comprendono
misure ottiche, comandi vocali o modifiche al catalogo Alexa.

## Fase 18A

Su Core 2026.12.2 abbiamo usato il [Marketplace integrato](https://www.hacs.xyz/docs/marketplace/).
Il catalogo ha riconosciuto il repository personalizzato come integrazione.
Disattivando le versioni preliminari, la proposta era il commit `2d13347`.
Includendole, il Marketplace ha proposto il tag `0.1.0-beta.1`.

| Prova | Riscontro |
|---|---|
| Installazione | Con la cartella del componente vuota e la configurazione HA conservata, il comando di installazione del Marketplace ha scaricato `0fdac9f`. Tutti i 147 file corrispondevano alla revisione, compresi 51 file del componente. |
| Primo riavvio | Caricati ASM e AMP. L’entità di aggiornamento segnalava la beta disponibile. Il pannello indicava revisione installata e tag proposto. |
| Aggiornamento | Dal pannello, **Aggiorna** e conferma della versione. Scaricati 151 file su 151 del tag. Dei 53 file necessari, 14 erano nuovi o cambiati. Tutti i 53 coincidevano con lo ZIP manuale. |
| Secondo riavvio | Il pannello indicava la beta installata e configurata. Dopo l’aggiornamento delle informazioni del repository, versione installata e disponibile coincidevano. Nessun aggiornamento pendente. |
| Persistenza | Stessa voce di configurazione, opzioni, inventario, impronta dei report e 19 identificativi diagnostici. Verificati 60 schemi, 252 campi e relativi obblighi dopo entrambi i riavvii. |
| Distribuzione | Il tag comprendeva 98 file di test nella cartella del componente. Spostati in `tests/integration/` nel sorgente. In una directory temporanea, l’estrattore del Marketplace e il validatore del manifest hanno accettato il nuovo archivio con i soli 53 file previsti. |
| Configurazione vuota | Archiviati fuori dal componente i soli 98 file di test verificati. Ripetuti in un Core isolato la prima configurazione, il rifiuto del duplicato, il ricaricamento e la rimozione. Disponibili 60 servizi e 19 entità diagnostiche. |

Era disponibile una sola release pubblica. Il primo passaggio usa il
comando WebSocket del Marketplace con la revisione completa. Per il secondo
abbiamo usato il pulsante nel browser. I due manifest riportano la stessa
versione, quindi abbiamo confrontato anche le impronte dei file. Resta
da verificare il passaggio tra due tag pubblicati. La correzione del
pacchetto non cambia il tag già distribuito. Questa fase non ha ripetuto
le scritture su Alexa delle prove precedenti.

## Beta 1

**14I · Luci composte.** Il servizio 27 ha prodotto tre frammenti YAML e
sei avvisi per le azioni degli script mancanti. La modalità Matter ha bloccato
il piano con una luce non registrata. Un processo separato dello stesso Core
ha caricato entrambi i template con gestori simulati. Per ciascun template
abbiamo verificato accensione, luminosità, rosso con luminosità, tonalità e
saturazione, bianco a 3500 K con luminosità, blu e spegnimento. Il template
Matter ha letto gli estremi della lampadina simulata con un arrotondamento
di 3 K sul limite inferiore.

Il test integrato del servizio 59 usa il controller reale con un client Matter
simulato. Parte da una lampadina irraggiungibile e senza alimentazione,
controlla RGB e luminosità, torna al bianco e verifica lo spegnimento.
Le regressioni coprono relè fermo, letture incoerenti e spegnimento parziale.
L’HTTP 400 riportato in tabella documenta il rifiuto osservato in laboratorio
senza un nodo Matter. Rimane da verificare un ciclo fisico di alimentazione.

**14L · Stanze e voce.** Le prove sintetiche coprono nomi ambigui, aree
ereditate, appartenenze duplicate, entità riapparse, dispositivi esterni,
membri non identificati e tapparelle prive di un controller compatibile.
In 38 l’anteprima salta le correzioni di direzione opposta per la stessa
entità. L’esecuzione le rifiuta prima della prima scrittura. In 39 restano
bloccate. Seleziona una direzione in 38 e rigenera il piano 37 dopo
l’aggiornamento. In caso di timeout o di destinazione non confermata la
stanza originale rimane assegnata. Il contesto dell’Echo e l’interpretazione
vocale effettiva restano da verificare sull’impianto.

**15–16 · Pannello e installazione.** In un Core temporaneo con configurazione
vuota abbiamo creato la voce ASM, verificato il rifiuto del duplicato,
scaricato, ricaricato e rimosso la voce. Il Core di laboratorio aggiornato
ha caricato ASM e AMP con 60 servizi, 252 campi e 19 entità diagnostiche.
Ripetute le [prove di lettura estesa](#fase-14h) con 604 dispositivi
sintetici. Sul catalogo autenticato, 22 passaggi riusciti e 13 facoltativi
indisponibili su 35. Nessun errore. Verificati anche i report 27, 37, 39,
49, 52 e 53. Ripristinate opzioni e cartella dei report. Nessuna nuova
scrittura sul catalogo Alexa in questa fase. La tabella conserva gli esiti
storici delle scritture e delle prove non ripetute.

## Fase 14H

Abbiamo confrontato 51 file installati, 19 entità diagnostiche, 60 schemi
e 252 campi. La prova funzionale riguarda le operazioni indicate in questa
sezione. Per gli altri servizi valgono i collaudi precedenti. La ricerca
usa letture del pannello e non richiede un nuovo servizio di Home Assistant.

| Prova | Risultato | Limite della prova |
|---|---|---|
| Inventario sintetico sull’istanza di prova | 604 dispositivi, 525 gruppi e 523 appartenenze in tre risposte del pannello. Verificate 13 pagine da massimo 50 dispositivi, ricerca oltre la riga 500 e quattro omonimi, due dei quali bloccati. | Chrome ha usato le risposte GET dell’installazione. Nessuna scrittura dal browser. |
| Richieste di pagina errate sulla stessa istanza | HTTP 400 per indice negativo o ripetuto e HTTP 409 per revisione diversa. | Opzioni e report originali verificati al termine. |
| Chrome a 1366 e 380 pixel con trasporto Amazon simulato | 608 dispositivi, 522 gruppi, 523 appartenenze. Sei voci con nome o alias condiviso, tre bloccate. Rinominato il solo omonimo scelto e verificato l’altro. | Verificati anche alias, ID esatto, filtro gruppi, conflitto dopo l’anteprima, destinazione assente e ultima pagina di revisione errata. |

**Catalogo Alexa reale.** Il catalogo autenticato rientrava nella prima
pagina API. Il pannello installato, pilotato da Chrome con trasporto
limitato alle richieste di prova, ha verificato la navigazione fra pagine,
il filtro duplicati e la ricerca del dispositivo e delle stanze. Come nella
14G abbiamo usato un dispositivo virtuale pubblicato da una skill esistente
e due gruppi temporanei creati con 37 e 38. Nessun dispositivo preesistente
è stato modificato. La prova non include comandi vocali o fisici.

Dopo un annullamento senza modifiche, cinque conferme hanno prodotto sei
scritture precedute dalle relative anteprime. Con 60 e 42 abbiamo cambiato
il nome e infine ripristinato quello originale. Con 22, 45 e 46 abbiamo
aggiunto il dispositivo ad A, spostato in B e rimosso da B. Il servizio
01 ha confermato entrambe le stanze prima della rimozione da A e la sola
B subito dopo. La coda è rimasta vuota al ricaricamento.

Le cinque proposte incoerenti descritte nella 14G hanno restituito di
nuovo HTTP 409, senza report né permessi di anteprima. I servizi 44 e 47
hanno eliminato i gruppi vuoti e il dispositivo virtuale. Tre letture hanno
confermato i nomi, le identità mascherate, le appartenenze e le gerarchie
iniziali. Ripristinate le opzioni e rimossi i soli report di prova.

Il [percorso nel pannello](VERIFICA_PANNELLO_IT.md#fase-14h) descrive i
filtri e le condizioni che richiedono un aggiornamento dell’elenco.

## Fase 14G

**Dal pannello al catalogo Alexa.** Dopo l'aggiornamento dell'istanza di
prova abbiamo confrontato i 60 servizi e i 252 campi con gli schemi
installati. Le prove funzionali di questa fase riguardano il nuovo modulo
e le operazioni indicate sotto. Le altre righe conservano le evidenze
delle fasi precedenti.

Come nella 14F, una skill già configurata ha pubblicato un dispositivo
virtuale temporaneo. I servizi 37 e 38 hanno creato due gruppi vuoti.
Chrome ha caricato il pannello installato tramite un collegamento di prova
che inoltrava le richieste alla sua API autenticata. Abbiamo usato i pulsanti
del [modulo](VERIFICA_PANNELLO_IT.md#fase-14g) per generare le proposte.

| Operazione dal modulo | Servizi | Riscontro |
|---|---|---|
| Annullamento | 60 e anteprima 42 | Il nome iniziale è rimasto invariato, il campo di conferma si è svuotato. |
| Rinomina | 60 → 42 → 01 | Nuovo nome verificato sullo stesso identificativo. |
| Aggiunta ad A | 22 → 45 → 01 | Il dispositivo appartiene solo ad A. |
| Spostamento da A a B | 22 → 45 → 01 → 46 → 01 | Il primo inventario conferma A e B. Quello finale conferma solo B. |
| Rimozione da B | 22 → 46 → 01 | Il dispositivo resta nel catalogo senza stanze. |
| Ripristino del nome | 60 → 42 → 01 | Nome originale sullo stesso dispositivo, coda vuota anche dopo il ricaricamento. |

Il ciclo completo comprende cinque conferme e sei scritture, ognuna con
anteprima. Una prima rinomina era già riuscita quando si è interrotto il
salvataggio locale delle prove. Prima di ripetere il ciclo abbiamo verificato
il risultato e ripristinato il nome dal modulo. Queste due rinomine sono
aggiuntive.

**Richieste respinte.** L'API ha restituito HTTP 409 per nome occupato,
identità della stanza incoerente, appartenenza assente, nome di partenza
obsoleto e campo inatteso. Nessuna di queste cinque richieste ha prodotto
un permesso di anteprima o un report. Le prove con dati sintetici includono
anche collisioni successive all'anteprima e destinazioni senza conferma.

**Pulizia.** I servizi 44 e 47 hanno eliminato i due gruppi vuoti e il
dispositivo di prova dopo anteprime e conferme separate. Abbiamo confrontato
nomi, identificativi mascherati, appartenenze e gerarchie con l'inventario
originale. Nessuna prova fisica o vocale.

## Fase 14F

**Dispositivo virtuale e due stanze temporanee.** Un adattatore HA ha
generato in memoria un `input_boolean`. Una skill Smart Home già configurata
ha inviato un solo `AddOrUpdateReport`. Dopo HTTP 202 il servizio 01 ha
confermato nel catalogo il nuovo dispositivo, il produttore, l'identità HA
e l'assenza di assegnazioni. L'invio mirato esterno non verifica il servizio
03 né l'adozione automatica mediante 38.

Abbiamo fornito al servizio 39 proposte manuali in una cartella separata.
La coda JavaScript del pannello, eseguita in Node con controlli di interfaccia
simulati, ha usato l'API autenticata dell'installazione di prova. Per ciascuna
delle sei scritture abbiamo verificato la revisione del piano, il permesso
di anteprima, la conferma `EXECUTE` e l'esito su un unico bersaglio.

| Passaggio | Operazione | Verifica con un nuovo inventario |
|---|---|---|
| Preparazione | 37 e 38, due piani da un'azione con impronta e anteprima | A e B hanno identificativi distinti, zero membri e nessun sottogruppo. |
| Rinomina | 42, nome corrente e nome di prova | Nuovo nome sullo stesso identificativo. |
| Assegnazione | 45, aggiunta ad A | Solo A contiene il dispositivo. |
| Spostamento | Selezionati 46 su A e poi 45 su B | La coda aggiunge prima B. Il servizio 01 conferma A e B. Dopo la rimozione da A un altro inventario mostra solo B. |
| Ripristino | 46 su B, poi 42 per il nome iniziale | Nessuna stanza assegnata e nome originale sullo stesso dispositivo. |
| Pulizia | 44 per ciascun gruppo vuoto e 47 per il dispositivo, con anteprime e conferme separate | Tre letture successive confermano l'assenza degli oggetti temporanei. |

Il confronto finale comprende identificativi mascherati, nomi, appartenenze
e gerarchia dei gruppi preesistenti. Abbiamo verificato anche le opzioni,
le impronte dei report originali e i file installati. Il ripristino in coda
ha richiesto operazioni inverse esplicite. Le eliminazioni sono state eseguite
separatamente. Nessun comando vocale o fisico.

La [guida allo spostamento](VERIFICA_PANNELLO_IT.md#fase-14f) distingue la
verifica automatica della destinazione dal controllo finale dell'operatore.
La mancata conferma dopo un'aggiunta è coperta da una prova simulata.

## Fase 14E

**ASM-026 corretto.** Il servizio 60 produce una proposta per la coda
partendo dal gruppo e dal nome scelti nel pannello. Il 43 richiede ancora
un'anteprima valida e la conferma. Nessun campo aggiunto ai moduli HA.

| Ambiente | Prova | Riscontro |
|---|---|---|
| Seconda istanza HA, AMP autenticato | Pulsanti del pannello installato, inventario 01, proposta 60 e anteprima 43 | Tre risposte HTTP 200. Un solo gruppo individuato, report `DRY_RUN` riletto e coda svuotata. Una proposta con nome occupato è stata respinta dall'API con HTTP 409. |
| Stessa istanza dopo la prova | Altra lettura 01 e confronto con la prima | Nessuna esecuzione su Alexa in 14E. Identificativi, nomi, appartenenze e gerarchia invariati. |
| Chrome con dati sintetici | Percorso completo a 1366 e 380 pixel, compreso annullamento | Zero scritture prima della conferma. Una sola rinomina simulata per prova, seguita dalla rilettura dello stesso gruppo con il nuovo nome. |
| Test locali | Piani 39 e 40, suggeritore 60 e coda 43 | Revisione manuale, nessuna applicazione automatica. Bloccati nomi occupati, piani superati, identità cambiate, proposte revocate o duplicate e inventari incompleti. |

Il nuovo percorso completo con scrittura è stato verificato con Alexa
simulata. La scrittura reale in 14D partiva da un input predisposto a mano.
Vedi la [procedura nel pannello](VERIFICA_PANNELLO_IT.md#fase-14e).

## Fase 14D

Il 14 dicembre sono stati richiamati 01, 02, 37, 38, 39, 43 e 44.
La sessione AMP era autenticata. Le scritture hanno riguardato un solo
gruppo temporaneo su Alexa. Nessun dispositivo ha ricevuto comandi.

| Passaggio | Operazione | Riscontro |
|---|---|---|
| Prima della prova | 02 e 01, sessione e inventario completo | Entrambi i nomi di prova erano liberi. |
| Creazione | 37 e 38, anteprima e conferma con impronta e limite di una modifica | Un nuovo identificativo, zero membri, nessun gruppo padre o figlio. |
| Proposta | 39, input manuale in una cartella separata, eliminazioni disabilitate | Una rinomina da riesaminare. Il suggeritore non l'ha generata autonomamente. |
| Rinomina | 43 via coda JavaScript, anteprima, conferma `EXECUTE` e verifica dei due report | Una sola azione. Esiti `preview` ed `executed`. La risposta di Alexa e una nuova lettura confermano il nuovo nome sullo stesso identificativo. |
| Eliminazione | 44 via servizio HA, dopo una nuova lettura e un'anteprima sul nome aggiornato | Gruppo ancora vuoto. Alexa ha restituito l'identificativo atteso. Due inventari successivi confermano l'assenza del gruppo e di entrambi i nomi. |

Il confronto ha verificato identificativi mascherati, nomi, appartenenze
e gerarchia di tutti i gruppi preesistenti. I dati iniziali e finali
coincidono. Ripristinate le opzioni del pannello e verificate le impronte
dei report originali. L'eliminazione è un'azione separata dal ripristino 41.

**ASM-026 · Rilevato in 14D e corretto in 14E.** Il servizio 39 classificava
la proposta come `unsupported_or_not_implemented`, benché la coda la eseguisse.
La [verifica del pannello](VERIFICA_PANNELLO_IT.md#fase-14d) descrive
il percorso provato e il limite nella generazione della proposta.

## Fase 14C

| Prova | Risultato verificato | Come si recupera |
|---|---|---|
| 16, 20, 58 · File | Su tre file sintetici con fine riga Windows, la conferma mancante blocca la modifica. Con conferma il contenuto corrisponde all'anteprima. Una seconda applicazione restituisce `NO_CHANGE` e non crea una nuova copia. | Ripristino manuale da `backup_path` eseguito per tutti e tre. SHA-256 identico tra originale, copia e file ripristinato. |
| 07 · Pulizia | Con un prefisso riservato al test, una cancellazione bloccata senza conferma, poi un file rimosso e il più recente conservato. Gli altri file sono rimasti intatti. | La pulizia non ha un comando inverso. Usare solo file sacrificabili per la prova. |
| 37–38 · Piano HA | Creazione di un piano e associazione dell'unica area temporanea indicata. Una nuova proposta per lo stesso stato restituisce `already_correct`. | Rimossi area e piano tramite i registri HA. Elenchi finali identici a quelli iniziali. Il servizio 41 non gestisce questa operazione. |
| 50 → 41 · Area HA | Assegnata una diagnostica ASM all'area temporanea. La stessa proposta è diventata obsoleta. Il ripristino ignora un report di sola anteprima. | Ripristino effettivo tramite 41 sul report di esecuzione. Secondo tentativo saltato con `stale_entity_area_rollback`. |
| 42, 43, 45, 46 · Coda | Servizi e gestore del pannello installati, richieste sintetiche e trasporto Amazon simulato in un processo isolato. Eseguite due rinomine, un'aggiunta e una rimozione. Sei riutilizzi del permesso respinti, come i cambi di piano o destinazione. | Le azioni dirette di coda non producono un piano inverso. In una prova separata 38 ha eseguito due rinomine e 41 ha ripristinato lo stato precedente del catalogo simulato. |

Con AMP autenticato, l'API del pannello ha rilasciato quattro permessi di
anteprima distinti per 42, 43, 45 e 46. Ogni report corrispondeva alla
revisione restituita e individuava un solo bersaglio. Una revisione errata
ha prodotto 409. Le proposte erano sintetiche, il catalogo reale è stato
consultato in sola lettura. I permessi non sono stati usati per scrivere.

**Correzioni verificate**

- **ASM-022**. In 14B tre impronte errate e il percorso di esclusione
  non supportato in 48 producevano HTTP 500. Ora i servizi e l'API del
  pannello rispondono 400 indicando il campo, senza esporre percorsi o
  impronte. Verificati sia il piano ordinario sia quello fisico in 38.
  Le dieci richieste non hanno creato report o modificato le sorgenti.
- **ASM-023**. I tre servizi di scrittura conservano i byte originali in
  copie univoche. Test locali coprono anche due copie ravvicinate, errori
  di sincronizzazione su disco e variazioni del file prima della copia.
- **ASM-024**. Per ripristinare l'area di un'entità da 50, ASM controlla
  assegnazione e dispositivo prima di scrivere e rilegge il registro dopo.
  In caso di dati incompleti o superati, verificare l'area manualmente.
- **ASM-025**. Durante la 14C, 37 ha restituito HTTP 500 sulla creazione
  di un piano HA. Ora ASM legge anche il registro dispositivi iterabile
  di Core 2026.12.2. La prova completa con 38 è riuscita dopo la correzione.

## Come leggere la matrice

- La numerazione segue [services.yaml](../custom_components/alexa_surface_manager/services.yaml).
  I numeri nella colonna dello scenario rimandano alle righe che forniscono gli input.
  La colonna dei campi elenca le 252 occorrenze nei moduli HA. I nomi e
  l'obbligatorietà coincidono con i moduli caricati. Il test copre gli
  scenari indicati, senza esaurire ogni valore o combinazione.
- HTTP indica la risposta alla prova principale da amministratore. Conta
  l'esito del report o dell'evento, anche quando HA risponde 200. Un piano
  con zero candidati lascia da verificare il ramo con dati utilizzabili.
- Tutti i servizi hanno rifiutato il campo imprevisto con `invalid_format`
  via WebSocket. Tutti hanno risposto 401 all'utente standard via REST.
  I tentativi con l'utente standard non hanno generato report.
- I parametri aggiuntivi degli [schemi](../custom_components/alexa_surface_manager/service_schemas.py)
  sono stati provati a parte. `plan_path` è un alias di `report_path` nelle
  righe 06, 09–13, 20, 50 e 57. In 48 lo schema accetta `ignore_path`, ma
  il gestore rifiuta esplicitamente un percorso non vuoto perché la
  sincronizzazione non applica esclusioni. Sono 262 occorrenze lato servizio.
- In 20, 38 e 58, `expected_source_hash` identifica il report esaminato.
  Il controllo e l'applicazione leggono gli stessi byte. Per eseguire le
  correzioni fisiche in 38 sono obbligatori l'impronta e la selezione
  esplicita di `physical_changes`. Controllare separatamente il bersaglio.

[Inventario](#inventario) · [Esposizione](#esposizione) · [Analisi](#analisi) ·
[Luci composte](#luci-composte) · [Compatibilità](#compatibilità) ·
[Stanze e piani](#stanze-e-piani) · [Modifiche](#modifiche) ·
[Voce e regole](#voce-e-regole) · [Controller e nomi](#controller-e-nomi) · [Rilievi](#rilievi)

## Inventario

| N. | Servizio | Campi del modulo HA | Prerequisito o prova | HTTP | Esito | Riscontro |
|---|---|---|---|---|---|---|
| 01 | `refresh_inventory` | `output_dir` | Inventario autenticato, ricerca e verifiche dopo le modifiche | 200 | Lettura | 14H, rilettura intermedia e finale dello spostamento. Tre pagine del pannello verificate separatamente su dati sintetici. |
| 02 | `check_alexa_session` | `output_dir` | Sessione AMP disponibile | 200 | Lettura | Amazon ha risposto 200, stato `ok` e zero errori. |
| 03 | `start_discovery` | `skill_id`, `skill_stage`, `request_id`, `pams_partner_id`, `execute`, `confirm`, `output_dir` | Skill fittizia, stage LIVE | 200 | Anteprima | `DRY_RUN` senza errori. Senza Skill ID, `BLOCKED` per `missing_skill_id`. Nessuna ricerca inviata. |
| 04 | `diff_inventory` | `before_path`, `after_path`, `output_dir` | Due percorsi da 01 | 200 | Confronto | Identità, nomi e appartenenze stabili. Variazioni di alimentazione separate in `group_state_changes`. Nessuna modifica strutturale. ASM-018. |
| 05 | `build_post_discovery_drift` | `output_dir` | Report 03 e 04 | 200 | Analisi | `not_applicable` dopo la sola anteprima. Con ricerca simulata, nessun avviso per il solo stato e un avviso per un sottogruppo sostituito. ASM-018. |
| 06 | `export_report` | `report_path`, `report_prefix`, `format`, `sections`, `output_dir` | JSON con una sezione e una riga di prova | 200 | Esportazione | Riaperti Markdown e CSV, entrambi contengono il valore atteso. |
| 07 | `prune_reports` | `execute`, `confirm`, `keep_latest`, `keep_days`, `prefixes`, `output_dir` | Due file di prova, prefisso dedicato e un file da tenere | 200 | Pulizia locale | Un file temporaneo eliminato dopo conferma. Ultimo file conservato, altri file invariati. |

## Esposizione

| N. | Servizio | Campi del modulo HA | Prerequisito o prova | HTTP | Esito | Riscontro |
|---|---|---|---|---|---|---|
| 08 | `audit_alexa_yaml` | `yaml_path`, `output_dir` | YAML con un master virtuale e un riferimento obsoleto | 200 | Analisi | Due righe, un'entità assente da HA e due assenti dal catalogo. |
| 09 | `build_alexa_yaml_plan` | `report_path`, `output_dir` | Audit 08 | 200 | Piano | Tre azioni da rivedere, nessuna promossa automaticamente. |
| 10 | `build_yaml_editor` | `report_path`, `plan_report_path`, `output_dir` | Audit 08 e piano 09 | 200 | Analisi | Distingue una voce da modificare e un'entità mancante. |
| 11 | `build_yaml_cleanup_plan` | `report_path`, `output_dir` | Piano 09, poi prova errata con 08 | 200 | Piano | Due azioni da rivedere. Con l'audit al posto del piano restituisce 400 senza creare un report. ASM-021. |
| 12 | `build_semantic_yaml_plan` | `report_path`, `output_dir` | Modello 25 | 200 | Piano | Due azioni classificate come sicure sul modello sintetico. |
| 13 | `build_approved_yaml_plan` | `report_path`, `actions`, `approval_note`, `output_dir` | Piano 12 e una selezione esplicita | 200 | Piano | Una proposta completa approvata. `actions` obbligatorio. Azioni assenti, estranee, alterate o duplicate fanno rifiutare l'intera richiesta. ASM-017 e ASM-020. |
| 14 | `render_alexa_yaml` | `report_path`, `output_dir` | Audit 08 | 200 | Anteprima file | Una voce generata e una bloccata. File di origine intatto. |
| 15 | `render_semantic_policy` | `report_path`, `output_dir` | Modello 25 | 200 | Anteprima file | Una voce generata, zero blocchi o avvisi. |
| 16 | `apply_semantic_policy` | `report_path`, `semantic_policy_path`, `execute`, `confirm`, `output_dir` | Risultato 15 e file semantico di prova | 200 | Scrittura e recupero | Una modifica alla policy semantica. Secondo passaggio senza modifiche e ripristino manuale verificato. |

## Analisi

| N. | Servizio | Campi del modulo HA | Prerequisito o prova | HTTP | Esito | Riscontro |
|---|---|---|---|---|---|---|
| 17 | `build_voice_ready_report` | `output_dir` | Report della cartella isolata | 200 | Analisi | `critical` per entità non presenti nella seconda istanza. Nessuna fonte mancante nella sintesi. |
| 18 | `build_attention_report` | `output_dir` | Sintesi 17 e fonti disponibili | 200 | Analisi | Stessi totali e gravità di 17, con azioni rapide. Nessuna correzione eseguita. |
| 19 | `run_voice_ready_check` | `output_dir` | Controllo completo senza YAML facoltativo | 200 | Parziale | Beta 1, 22 passaggi riusciti e 13 facoltativi indisponibili su 35. Nessun errore. Verificata la revisione del report del pannello. |
| 20 | `apply_alexa_yaml_plan` | `report_path`, `expected_source_hash`, `yaml_path`, `actions`, `max_actions`, `execute`, `confirm`, `output_dir` | Piano 13, impronta, file YAML e limite di un'azione | 200 | Scrittura e recupero | Aggiunta una sola esclusione, poi ripristino da copia. Impronta errata respinta con 400. Vedi ASM-017 e ASM-023. |
| 21 | `list_rooms` | `output_dir` | Inventario Alexa | 200 | Lettura | Elenco dei gruppi con verifica dei nomi duplicati e dei gruppi vuoti. |
| 22 | `build_room_membership_editor` | `output_dir` | Selezione del dispositivo e ricerca della stanza | 200 | Proposta | 14G e 14H, aggiunta, spostamento e rimozione. In 14H HTTP 409 per identità della stanza incoerente o appartenenza assente. |
| 23 | `audit_complex_devices` | `output_dir` | Inventario con luci a colori | 200 | Analisi | Classifica le capacità colore e controlla i duplicati logici. |

## Luci composte

| N. | Servizio | Campi del modulo HA | Prerequisito o prova | HTTP | Esito | Riscontro |
|---|---|---|---|---|---|---|
| 24 | `validate_semantic_policy` | `semantic_policy_path`, `output_dir` | File semantico sintetico | 200 | Validazione | Un dispositivo valido, zero errori e avvisi. |
| 25 | `build_semantic_device_model` | `yaml_path`, `scripts_path`, `semantic_policy_path`, `package_paths`, `output_dir` | YAML, script, pacchetto e modello semantico di prova | 200 | Analisi | Un dispositivo da rivedere, due proposte, nessun errore di lettura. |
| 26 | `build_master_feature_wizard` | `report_path`, `output_dir` | Modello 25 | 200 | Analisi | Una scheda da rivedere e due azioni successive. |
| 27 | `build_master_feature_create_plan` | `name`, `master_entity`, `power_entity`, `feature_entity`, `area`, `supported_features`, `verified_matter`, `display_category`, `package_path`, `yaml_path`, `semantic_policy_path`, `output_dir` | Piano per relè e luce virtuali, poi modalità Matter | 200 | Anteprima file | Beta 1, tre frammenti e avvisi per sei script mancanti. Nessun frammento in modalità Matter senza registrazione. Provati i template sul motore HA con gestori simulati. |

## Compatibilità

| N. | Servizio | Campi del modulo HA | Prerequisito o prova | HTTP | Esito | Riscontro |
|---|---|---|---|---|---|---|
| 28 | `build_native_discovery_preview` | `yaml_path`, `output_dir` | YAML con una sola luce virtuale on/off | 200 | Simulazione | Un endpoint pronto con tre capacità. Nessun invio ad Alexa. |
| 29 | `build_native_readiness_report` | `report_path`, `output_dir` | Anteprima 28 | 200 | Simulazione | Tre interfacce, una con direttive. Segnala un gestore da implementare anche con stato `ready`. |
| 30 | `build_native_state_report_preview` | `report_path`, `output_dir` | Anteprima 28 e stato HA virtuale | 200 | Simulazione | Due proprietà pronte, nessuna bloccata. |
| 31 | `build_native_directive_plan` | `report_path`, `output_dir` | Anteprima 28 | 200 | Simulazione | Due direttive e due righe di stato, nessuna mappatura manuale richiesta. |
| 32 | `build_native_handler_fixtures` | `report_path`, `output_dir` | Piano 31 | 200 | Simulazione | Due casi di prova creati e nessuno saltato. |
| 33 | `build_native_dispatch_dry_run` | `report_path`, `state_report_path`, `output_dir` | Casi 32 e proprietà 30 | 200 | Simulazione | Due direttive elaborate, zero errori e nessuna proprietà mancante sostituita da un segnaposto. Nessuna attuazione. |

## Stanze e piani

| N. | Servizio | Campi del modulo HA | Prerequisito o prova | HTTP | Esito | Riscontro |
|---|---|---|---|---|---|---|
| 34 | `audit_alexa_to_ha` | `domains`, `manufacturer`, `include_external`, `ignore_path`, `output_dir` | AMP e registri della seconda istanza | 200 | Analisi | Distingue entità HA assenti e dispositivi esterni ammessi. L'assenza locale non prova che un dispositivo sia dismesso. |
| 35 | `build_room_sync_plan` | `domains`, `manufacturer`, `include_external`, `include_empty_groups`, `ignore_path`, `output_dir` | Stanze Alexa e aree HA | 200 | Piano | Restituisce proposte da rivedere. Nessuna modifica automatica. |
| 36 | `build_room_assignment_editor` | `domains`, `manufacturer`, `include_external`, `ignore_path`, `output_dir` | Stanze Alexa e registri HA | 200 | Analisi | Separa le entità mancanti dai dispositivi senza stanza. |
| 37 | `build_repair_plan` | `physical_changes`, `domains`, `manufacturer`, `include_snapshot`, `output_dir` | Piano senza snapshot e direzioni alternative per HA e Alexa | 200 | Piano | Beta 1, report riletto e validato. Le simulazioni escludono aree ambigue ed entità ancora attive dalle correzioni improprie. In 14D e 14F–14H una creazione per piano. |
| 38 | `apply_repair_plan` | `expected_source_hash`, `plan_path`, `report_path`, `sections`, `max_actions`, `allow_delete`, `execute`, `confirm`, `output_dir` | Piano 37, sezioni esplicite e impronta | 200 | Scrittura HA e Alexa | Area HA e gruppi di prova nelle fasi precedenti. In 14L verifiche simulate delle direzioni opposte, delle identità cambiate e della destinazione prima della rimozione. |
| 39 | `build_autofix_plan` | `plan_path`, `report_path`, `include_delete_groups`, `output_dir` | Piano 37 e proposte manuali | 200 | Piano | In 14F cinque piani per sei azioni di coda. Nella beta verificato il report e in simulazione il blocco delle correzioni opposte anche con revisione manuale. |
| 40 | `apply_autofix_plan` | `plan_path`, `report_path`, `include_manual_review`, `allow_delete_groups`, `max_actions`, `execute`, `confirm`, `output_dir` | Due piani 39, limite di un'azione | 200 | Anteprima | Zero azioni sul piano bloccato, una rinomina simulata sul sintetico. Zero applicazioni. |
| 41 | `rollback_apply_report` | `plan_path`, `report_path`, `sections`, `max_actions`, `execute`, `output_dir` | Anteprima di rinomina e report di esecuzione dell’assegnazione 50 | 200 | Ripristino HA | Ripristinata l’area precedente tramite il report di 50. Tentativo ripetuto e fonte di sola anteprima ignorati. |

## Modifiche

| N. | Servizio | Campi del modulo HA | Prerequisito o prova | HTTP | Esito | Riscontro |
|---|---|---|---|---|---|---|
| 42 | `rename_endpoint` | `entity_id`, `name`, `endpoint_id`, `manufacturer`, `new_name`, `expected_current_name`, `execute`, `allow_multiple`, `output_dir` | Dispositivo virtuale con nome attuale verificato | 200 | Rinomina Alexa | 14F–14H, nome modificato e ripristinato. In 14H annullamento e conferme verificati. La rinomina di un omonimo è stata provata sul catalogo sintetico. |
| 43 | `rename_group` | `group_name`, `group_id`, `new_name`, `expected_current_name`, `execute`, `output_dir` | Gruppo temporaneo in 14D e proposta dal pannello in 14E | 200 | Rinomina Alexa | In 14D rinomina reale con lo stesso identificativo dopo la rilettura. In 14E anteprima autenticata dai pulsanti ed esecuzione completa con Alexa simulata. |
| 44 | `delete_group` | `group_name`, `group_id`, `expected_current_name`, `execute`, `confirm`, `output_dir` | Gruppo con membri in 14C e gruppi vuoti in 14D e 14F–14H | 200 | Eliminazione Alexa | `SKIPPED` con `group_not_empty` sul primo. In 14H eliminati due gruppi vuoti con anteprime separate e verifica della loro assenza. |
| 45 | `add_endpoint_to_group` | `group_name`, `group_id`, `entity_id`, `name`, `endpoint_id`, `manufacturer`, `execute`, `allow_multiple`, `output_dir` | Dispositivo virtuale e due gruppi temporanei | 200 | Aggiunta Alexa | 14F–14H, aggiunta ad A e poi a B. In 14H il filtro trova la destinazione e ASM conferma entrambe le stanze prima della rimozione. |
| 46 | `remove_endpoint_from_group` | `group_name`, `group_id`, `entity_id`, `name`, `endpoint_id`, `manufacturer`, `execute`, `allow_multiple`, `output_dir` | Appartenenza verificata in ciascuna stanza | 200 | Rimozione Alexa | 14F–14H, rimozione da A durante lo spostamento e poi da B. Verificati prima solo B e infine nessuna assegnazione. |
| 47 | `delete_endpoint` | `entity_id`, `name`, `endpoint_id`, `manufacturer`, `expected_current_name`, `execute`, `confirm`, `allow_multiple`, `output_dir` | Dispositivo virtuale isolato, nome originale ripristinato | 200 | Eliminazione Alexa | Nome atteso facoltativo in anteprima e obbligatorio per eseguire (ASM-020). In 14F e 14H un solo bersaglio confermato, HTTP 200 e assenza verificata. |
| 48 | `sync_rooms_from_ha_areas` | `domains`, `manufacturer`, `remove_wrong_groups`, `execute`, `confirm`, `max_actions`, `output_dir` | Registri locali senza corrispondenze, rimozioni disabilitate | 200 | Nessun candidato | Righe con `entity_not_found`, zero operazioni. Con `ignore_path` non vuoto restituisce 400. |
| 49 | `suggest_ha_areas_from_alexa` | `domains`, `manufacturer`, `output_dir` | Inventario e registri locali | 200 | Nessun candidato | Valutazione eseguita, righe saltate. Nessuna assegnazione utilizzabile in questa installazione. |
| 50 | `apply_ha_area_suggestions` | `report_path`, `actions`, `max_actions`, `execute`, `confirm`, `output_dir` | Report 49 e proposta controllata su una diagnostica ASM e area temporanea | 200 | Scrittura HA | Una sola assegnazione su una diagnostica. Proposta obsoleta respinta, ripristino verificato in 41. |

## Voce e regole

| N. | Servizio | Campi del modulo HA | Prerequisito o prova | HTTP | Esito | Riscontro |
|---|---|---|---|---|---|---|
| 51 | `build_voice_surface_report` | `domains`, `include_external`, `output_dir` | Catalogo Alexa e stanze | 200 | Analisi | Report per stanza e sezione separata per i dispositivi senza stanza. In 14L verifiche sintetiche su identità esterne e gruppi omonimi. |
| 52 | `build_voice_command_report` | `commands`, `rooms`, `include_external`, `output_dir` | Comandi predefiniti e stanze | 200 | Simulazione | Beta 1, verificato il report. Compatibilità indicativa dei controller e segnalazione dei membri non identificati. Nessun comando vocale o fisico. |
| 53 | `build_homeless_triage` | `include_external`, `ignore_path`, `output_dir` | Dispositivi senza stanza, inclusi quelli esterni | 200 | Analisi | Propone regole di esclusione distinte dalle modifiche ai gruppi. |
| 54 | `validate_policy` | `ignore_path`, `output_dir` | File di esclusioni sintetico con lista vuota | 200 | Validazione | Nessun errore, valore sconosciuto o obsoleto. |
| 55 | `build_policy_editor` | `ignore_path`, `triage_report_path`, `include_suggestions`, `output_dir` | Report 53 e regole 54 | 200 | Analisi | Separa le proposte dalle regole già presenti. Nessun errore di lettura. |
| 56 | `render_policy` | `ignore_path`, `triage_report_path`, `include_suggestions`, `output_dir` | Report 53 e file di regole | 200 | Anteprima file | Genera il contenuto proposto senza duplicati o errori. File invariato. |
| 57 | `build_approved_policy_plan` | `ignore_path`, `report_path`, `entries`, `approval_note`, `output_dir` | Editor 55, poi due proposte sintetiche | 200 | Piano | Una scelta esplicita produce una voce. `entries` obbligatorio. Lista vuota, assente, duplicata o con voci estranee respinta con 400. ASM-016. |
| 58 | `apply_policy` | `report_path`, `expected_source_hash`, `ignore_path`, `execute`, `confirm`, `output_dir` | Piano 57 con una voce, impronta e file isolato | 200 | Scrittura e recupero | Una regola approvata, scritta e rimossa ripristinando il backup. Impronta errata respinta con 400. |

## Controller e nomi

| N. | Servizio | Campi del modulo HA | Prerequisito o prova | HTTP | Esito | Riscontro |
|---|---|---|---|---|---|---|
| 59 | `control_master_light` | `master_entity`, `power_entity`, `feature_entity`, `operation`, `brightness`, `color_temp_kelvin`, `hs_color`, `rgb_color`, `execute`, `confirm` | Tre stati virtuali, prima senza policy e poi con abbinamento valido | 400 | Blocco previsto | Evento `failed` con istruzioni per `semantic_policy_missing` e `feature_must_be_registered_matter_light`. Nessun nodo Matter nel laboratorio. ASM-019. Vedi [18B](#fase-18b) per le prove fisiche. |
| 60 | `build_rename_advisor` | `manufacturer`, `include_external`, `output_dir` | Letture generali e scelta di un gruppo o dispositivo dal pannello | 200 | Proposta | 14E, anteprima con 43. In 14G e 14H una sola rinomina per 42. Nome occupato respinto con 409. |

## Rilievi

Le sei correzioni sono state provate sulla seconda istanza. Per i casi di
approvazione, una singola voce non valida blocca l'intero insieme. I test
hanno controllato anche che i rifiuti lasciassero invariati i file.

| Caso | In 14A | Dopo l'aggiornamento alla 14B |
|---|---|---|
| **ASM-016 · Regole** (57–58) | Con due suggerimenti, la lista vuota o omessa li includeva entrambi. | Una voce esplicita produce una sola voce e una differenza in anteprima. Con lista vuota, assente, duplicata, estranea o mista il servizio restituisce 400. |
| **ASM-017 · Esposizione YAML** (13 e 20) | Una richiesta estranea alla fonte veniva approvata. Il successivo controllo dell'impronta consentiva di simularla. | Il servizio e tutti i parametri devono corrispondere a una sola proposta. Il servizio rifiuta con 400 azioni estranee, modificate, duplicate o miste. Anche 20 rifiuta la selezione estranea. Un'azione valida genera una sola modifica prevista e zero applicate. |
| **ASM-018 · Confronto** (04–05) | Un cambio di alimentazione poteva generare un avviso dopo la ricerca. | Le due letture del catalogo hanno mostrato solo variazioni di stato. Con dati sintetici, il solo stato e il riordino dei figli danno `drift_total=0`. La sostituzione di un figlio a numero invariato dà `warning` e `drift_total=1`. |
| **ASM-019 · Luce composta** (59) | HTTP 500 con `FileNotFoundError` se mancava la policy. | HTTP 400 con indicazione del file mancante. Dopo aver fornito la policy, 400 con istruzioni sulla luce Matter necessaria. Messaggi verificati sia nella risposta sia nell'evento. |
| **ASM-020 · Moduli** (13, 47, 57) | `actions` appariva facoltativo e il nome atteso era obbligatorio anche in anteprima. | I moduli richiedono `actions` e `entries` per le due approvazioni. Le due anteprime di cancellazione con e senza nome atteso sono riuscite. L'esecuzione richiede ancora nome attuale e conferma. |
| **ASM-021 · Pulizia** (11) | Passando l'audit 08 si otteneva 200 con zero proposte. | L'audit produce 400. Il piano 09 produce due proposte, anche nell'API del pannello. Un test locale conferma che un piano valido senza azioni continua a essere accettato. |

### Pannello e servizi diretti

Nell'API del pannello, tre richieste valide (11, 13 e 57) hanno restituito
200 con il nome del report e la sua revisione. Per ogni risposta sono stati
verificati file, impronta e numero di voci. Con una fonte errata o una
selezione estranea, le stesse operazioni hanno restituito 400. I due tentativi
di approvare selezioni vuote sono stati respinti dal pannello con 409 prima
di chiamare il servizio. I test sui pulsanti restano separati.

Per i report precedenti, 05 esclude un cambio di solo stato quando i dettagli
del vecchio confronto consentono di riconoscerlo. Lo stesso esempio che in
14A generava un avviso ora restituisce `ok`. Se mancano i dettagli, ripetere
04 e 05. Gli storici esistenti non vengono riscritti.

## Ripetizione e limiti

1. Su una seconda istanza confrontare i servizi e i campi registrati con il
   catalogo. Usare un amministratore e un utente standard di prova. Separare
   i report esistenti, le prove dirette e il flusso 19.
2. Leggere la sessione e l'inventario. Per le prove YAML creare uno stato
   virtuale per ciascun ruolo (master, relè, luce), un riferimento obsoleto
   e una policy di esempio. Per 28–33 usare solo il master on/off esistente.
   Controllare che le direttive elaborate siano due.
3. Per 19 partire da una cartella vuota e ripetere sullo stesso percorso.
   Il secondo inventario rende possibile il confronto. Le 13 verifiche
   opzionali dipendono da YAML, modello e compatibilità. Gli input di prova
   delle chiamate singole non sostituiscono i file predefiniti del flusso.
4. Confrontare i due inventari, le impronte delle sorgenti e la cartella
   originale. Rimuovere i dati temporanei e verificare pannello, sessione,
   60 servizi e 19 entità diagnostiche. Tutti questi riscontri sono riusciti.

Restano da provare la ricerca tramite 03, l'adozione tramite 38,
le funzioni che richiedono hardware e i casi senza candidati.
Il [riferimento dei servizi](RIFERIMENTO_SERVIZI_IT.md)
descrive gli input. Il [registro del pannello](VERIFICA_PANNELLO_IT.md)
riporta le prove precedenti.
