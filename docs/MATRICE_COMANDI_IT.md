# Matrice dei comandi del pannello

[Metodo, problemi riprodotti e correzioni suggerite](VERIFICA_PANNELLO_IT.md)

Per le chiamate dirette di Home Assistant consulta la
[matrice dei 60 servizi aggiornata alla beta 2](MATRICE_SERVIZI_14A_IT.md).
La [verifica finale](VERIFICA_PANNELLO_IT.md#fase-15) copre entrambe le
larghezze dello schermo, il wizard e i comandi che richiedono altri dati.
La [prova 14H](VERIFICA_PANNELLO_IT.md#fase-14h) copre **Precedenti**,
**Successivi**, ricerca per ID, nome, alias, produttore e stanza, filtro
**Solo nomi duplicati** e ricerca gruppi. I filtri agiscono nel browser.
La lettura a pagine richiede l’accesso amministrativo al pannello.

In **Risolvi → Gestisci un dispositivo Alexa** puoi cambiare un nome o
una stanza. La [prova 14G](VERIFICA_PANNELLO_IT.md#fase-14g) parte dal
modulo e termina con la rilettura automatica del catalogo reale.
In **Risolvi → Rinomina un gruppo Alexa** puoi scegliere il gruppo e
preparare una rinomina da verificare in coda. La
[procedura 14E](VERIFICA_PANNELLO_IT.md#fase-14e) descrive i controlli
e la rilettura dopo la conferma.
La [prova della coda su Alexa](VERIFICA_PANNELLO_IT.md#fase-14d) ha
verificato la rinomina di un gruppo vuoto da una proposta manuale.
La creazione e la rimozione sono passate dai servizi HA di ASM.
La [prova con un dispositivo virtuale](VERIFICA_PANNELLO_IT.md#fase-14f)
ha verificato le altre tre operazioni della coda sul catalogo reale.
Le tabelle qui sotto descrivono il pannello e le prove sintetiche precedenti.

## Verifica dopo le fasi 4–10

| Controllo sul pannello assemblato | Risultato con dati sintetici |
|---|---|
| Catalogo | 61 schede per 59 servizi distinti. Il sessantesimo servizio è il controller interno per i template. |
| Schede informative | 7 schede prive di pulsante di invio. |
| Schede con azione | Su 54 pulsanti, 50 generano una richiesta intercettata senza esecuzione reale e 4 richiedono prima un dato o una selezione. |
| Percorsi con dati mancanti | `start_discovery`, `build_approved_policy_plan`, `build_master_feature_create_plan` e `rollback_apply_report` guidano alla compilazione o selezione senza invio immediato. |
| Coda | I test dei quattro percorsi verificano l'anteprima vincolata al piano, il destinatario e il rifiuto del riuso. |
| Moduli HA | I campi aggiunti, gli alias mantenuti e il limite di `ignore_path` sono descritti in fondo alla pagina. |

Le righe del rilievo iniziale documentano i casi da riprodurre. Per le
verifiche successive consulta la [revisione aggiornata](VERIFICA_PANNELLO_IT.md).

## Rilievo iniziale prima delle correzioni

Incrocio tra catalogo JavaScript, pulsanti, richieste generate, permessi del
pannello, schemi registrati e gestori Python in un ambiente simulato.

- **Invii** conta le richieste generate dalle schede, dai pulsanti dichiarativi
  e dal modulo Discovery. Le prove aggiuntive sono indicate come «indiretto»
  oppure «rifiutato». Nessuna prova del backend ha eseguito modifiche.
- **Pannello** indica la facoltà massima prevista dal server. «Coda» indica
  le quattro sole modifiche eseguibili dopo conferma. «Prova» indica che un
  servizio in grado di scrivere è limitato all'anteprima nel pannello.
  «Report» può creare file locali. Le chiamate dirette HA seguono altri vincoli.
- **Senza YAML** descrive il percorso simulato in assenza dei file facoltativi.
  «Risposta» significa solo che il gestore ha risposto. «Prerequisito» indica
  un'eccezione dovuta a un file o a un report mancante. «Rifiuto» indica HTTP
  400 previsto dall'API. Non si deduce il funzionamento di Alexa dalla risposta.
- Con i file minimi e i report prodotti dalle prove precedenti l'API simulata
  risponde per 58 servizi distinti. Restano possibili risultati bloccati,
  vuoti o parziali. Nei quattro casi di coda si è provata la sola anteprima
  con destinatari sintetici. Il controller interno e la cancellazione di un
  dispositivo sono stati correttamente esclusi dall'API del pannello.

## Diagnostica

| Servizio e dicitura | Invii | Pannello | Senza YAML | Evidenza o limite |
|---|---:|---|---|---|
| `check_alexa_session` · Verifica la sessione Alexa | 4 | Report | Risposta | — |
| `build_attention_report` · Prossime azioni consigliate | 2 | Report | Risposta | Senza sorgenti il riepilogo del flusso può essere saltato. |
| `audit_alexa_to_ha` · Verifica i dispositivi Home Assistant | 3 | Report | Risposta | — |

## Inventario

| Servizio e dicitura | Invii | Pannello | Senza YAML | Evidenza o limite |
|---|---:|---|---|---|
| `refresh_inventory` · Aggiorna l'elenco dispositivi | 2 | Report | Risposta | 14H, elenco aggiornato e riletto dopo ogni modifica. Filtri locali e pagine verificate separatamente. |
| `start_discovery` · Aggiorna i dispositivi rilevati da Alexa | 3 | Prova | Risposta | Due ingressi senza Skill ID bloccati. Solo il modulo compilato genera una simulazione. |
| `diff_inventory` · Confronta due elenchi dispositivi | 2 | Report | Risposta | Con una sola versione il confronto è saltato. Con due è possibile. |
| `build_post_discovery_drift` · Differenze dopo l'aggiornamento dispositivi | 2 | Report | Risposta | Ricalcolo dello storico. Non avvia una ricerca. |
| `build_rename_advisor` · Suggerisci nomi più chiari | 2 | Report | Risposta | Rinomina da modulo per gruppi (14E) e dispositivi (14G e 14H). Omonimi verificati in simulazione. |

## Comandi vocali

| Servizio e dicitura | Invii | Pannello | Senza YAML | Evidenza o limite |
|---|---:|---|---|---|
| `build_voice_ready_report` · Prepara lo stato dei comandi vocali | 2 | Report | Risposta | Un report critico può essere prodotto da un passaggio completato. |
| `run_voice_ready_check` · Verifica i comandi vocali | 3 | Report | Risposta | Senza YAML, 3 errori diretti e 12 passi saltati su 35. Con YAML, 35 terminati. |
| `build_voice_surface_report` · Analizza cosa è esposto alla voce | 2 | Report | Risposta | — |
| `build_voice_command_report` · Analizza i comandi vocali | 2 | Report | Risposta | — |

## Stanze

| Servizio e dicitura | Invii | Pannello | Senza YAML | Evidenza o limite |
|---|---:|---|---|---|
| `list_rooms` · Elenca le stanze Alexa | 2 | Report | Risposta | — |
| `build_room_membership_editor` · Rivedi i dispositivi nella stanza | 2 | Report | Risposta | 14G e 14H, aggiunta, rimozione o spostamento. In 14H ricerca della stanza nel modulo. |
| `build_room_assignment_editor` · Assegna i dispositivi alle stanze | 2 | Report | Risposta | — |
| `build_room_sync_plan` · Prepara l'allineamento delle stanze / Prepara la pulizia dei dispositivi esterni | 4 | Report | Risposta | Verificate entrambe le configurazioni, inclusa quella per gli esterni. |
| `sync_rooms_from_ha_areas` · Allinea le stanze con Home Assistant | 2 | Prova | Risposta | Campo accettato ma assente dal modulo HA — `ignore_path`. |
| `suggest_ha_areas_from_alexa` · Suggerisci le aree per Home Assistant | 2 | Report | Risposta | — |
| `apply_ha_area_suggestions` · Aggiorna le stanze in Home Assistant | 2 | Prova | Risposta | Campo accettato ma assente dal modulo HA — `plan_path`. |
| `build_homeless_triage` · Analizza i dispositivi senza stanza | 2 | Report | Risposta | — |

## Dispositivi esposti

| Servizio e dicitura | Invii | Pannello | Senza YAML | Evidenza o limite |
|---|---:|---|---|---|
| `audit_alexa_yaml` · Verifica la configurazione di esposizione | 2 | Report | Prerequisito | — |
| `build_alexa_yaml_plan` · Prepara il piano di esposizione | 2 | Report | Prerequisito | Campo accettato ma assente dal modulo HA — `plan_path`. |
| `build_yaml_editor` · Prepara le modifiche all'esposizione | 2 | Report | Prerequisito | Campo accettato ma assente dal modulo HA — `plan_path`. |
| `build_yaml_cleanup_plan` · Prepara la pulizia dell'esposizione | 2 | Report | Prerequisito | Campo accettato ma assente dal modulo HA — `plan_path`. |
| `build_semantic_yaml_plan` · Prepara l'esposizione dei dispositivi composti | 2 | Report | Prerequisito | Campo accettato ma assente dal modulo HA — `plan_path`. |
| `build_approved_yaml_plan` · Approva il piano di esposizione | indiretto | Report | Prerequisito | Richiede righe selezionate e un piano sorgente. Campo accettato ma assente dal modulo HA — `plan_path`. |
| `render_alexa_yaml` · Mostra l'anteprima della configurazione | 2 | Report | Prerequisito | — |
| `apply_alexa_yaml_plan` · Applica le modifiche all'esposizione | 2 | Prova | Prerequisito | Campo accettato ma assente dal modulo HA — `plan_path`. |

## Regole

| Servizio e dicitura | Invii | Pannello | Senza YAML | Evidenza o limite |
|---|---:|---|---|---|
| `validate_policy` · Verifica le regole | 2 | Report | Risposta | — |
| `build_policy_editor` · Rivedi le regole di esclusione | 2 | Report | Risposta | La navigazione alla fonte può nascondere le righe. |
| `render_policy` · Mostra l'anteprima delle regole | 2 | Report | Risposta | — |
| `build_approved_policy_plan` · Prepara le regole approvate | 2 | Report | Risposta | In 14A una lista vuota poteva includere ogni suggerimento. Dalla 14B il servizio richiede una selezione esplicita e verifica le proposte nell'editor. `plan_path` è un alias tecnico. |
| `apply_policy` · Applica le regole | 4 | Prova | Risposta | Anche i due pulsanti generici della guida chiamano questo servizio. |
| `render_semantic_policy` · Mostra l'anteprima delle regole composte | 2 | Report | Prerequisito | — |
| `apply_semantic_policy` · Applica le regole dei dispositivi composti | 2 | Prova | Prerequisito | — |
| `validate_semantic_policy` · Verifica le regole dei dispositivi composti | 2 | Report | Risposta | — |

## Compatibilità Alexa

| Servizio e dicitura | Invii | Pannello | Senza YAML | Evidenza o limite |
|---|---:|---|---|---|
| `audit_complex_devices` · Analizza i dispositivi con più funzioni | 2 | Report | Risposta | — |
| `build_semantic_device_model` · Analizza la struttura dei dispositivi composti | 2 | Report | Prerequisito | — |
| `build_master_feature_wizard` · Prepara la funzione principale | 2 | Report | Prerequisito | — |
| `build_master_feature_create_plan` · Crea la funzione principale | 2 | Report | Risposta | La scheda invia dati vuoti. Una proposta bloccata e nessun frammento. |
| `build_native_discovery_preview` · Anteprima dei dispositivi per Alexa | 2 | Report | Prerequisito | — |
| `build_native_readiness_report` · Verifica la prontezza dell'integrazione | 2 | Report | Prerequisito | Bloccato con inventario di prova vuoto. |
| `build_native_directive_plan` · Prova i comandi dell'integrazione | 2 | Report | Prerequisito | Bloccato con inventario di prova vuoto. |
| `build_native_handler_fixtures` · Dati di test compatibilità | 2 | Report | Prerequisito | — |
| `build_native_dispatch_dry_run` · Prova l'instradamento dei comandi | 2 | Report | Prerequisito | Il campo state_report_path del modulo è rifiutato dallo schema. |
| `build_native_state_report_preview` · Stato dei dispositivi visti da Alexa | 2 | Report | Prerequisito | Bloccato con inventario di prova vuoto. |

## Report

| Servizio e dicitura | Invii | Pannello | Senza YAML | Evidenza o limite |
|---|---:|---|---|---|
| `export_report` · Esporta l'ultimo report in CSV / Esporta l'ultimo report in Markdown | 4 | Report | Risposta | CSV e Markdown distinti. Report assente dai dati del pannello. Campo accettato ma assente dal modulo HA — `plan_path`. |
| `prune_reports` · Ripulisci i report più vecchi | 2 | Prova | Risposta | Simulazione. La rimozione effettiva non è annullabile dal pannello. |

## Modifiche

| Servizio e dicitura | Invii | Pannello | Senza YAML | Evidenza o limite |
|---|---:|---|---|---|
| `build_repair_plan` · Prepara un piano di correzione | 2 | Report | Risposta | — |
| `apply_repair_plan` · Applica il piano di correzione | 2 | Prova | Risposta | — |
| `build_autofix_plan` · Prepara le correzioni automatiche | 2 | Report | Risposta | — |
| `apply_autofix_plan` · Applica le correzioni selezionate | 2 | Prova | Risposta | — |
| `rollback_apply_report` · Ripristina le modifiche applicate | 2 | Prova | Risposta | In assenza di selezione simula il ripristino dell’ultimo report di riparazione. |
| `rename_endpoint` · Rinomina il dispositivo Alexa | indiretto | Coda | Risposta | 14G e 14H, modifica e ripristino del nome verificati sullo stesso dispositivo. |
| `rename_group` · Rinomina il gruppo Alexa | indiretto | Coda | Risposta | In 14E anteprima autenticata, conferma e rilettura con Alexa simulata. |
| `delete_group` · Rimuovi la stanza Alexa | indiretto | Prova | Risposta | Si può simulare. L’esecuzione da pannello è vietata. |
| `add_endpoint_to_group` · Aggiungi il dispositivo alla stanza | indiretto | Coda | Risposta | 14G e 14H, aggiunta diretta e prima parte dello spostamento verificate su Alexa. |
| `remove_endpoint_from_group` · Togli il dispositivo dalla stanza | indiretto | Coda | Risposta | 14G e 14H, rimozione singola e seconda parte dello spostamento verificate su Alexa. |
| `delete_endpoint` · Rimuovi il dispositivo da Alexa | rifiutato | Escluso | Rifiuto | La scheda rimanda ai piani. La richiesta diretta del pannello è vietata. Campo accettato ma assente dal modulo HA — `output_dir`. |

## Controller interno

| Servizio e dicitura | Invii | Pannello | Senza YAML | Evidenza o limite |
|---|---:|---|---|---|
| `control_master_light` · Interno | rifiutato | Escluso | Rifiuto | Riservato ai template. Accesso dal pannello respinto come previsto. |

### Campi dei moduli HA

Il controllo confronta i 60 schemi registrati con i campi di `services.yaml`. Riproduce inoltre il passaggio dal filtro del pannello allo schema e al gestore di `build_native_dispatch_dry_run`. Le prove usano report sintetici, senza invocare dispositivi o servizi cloud.

| Servizio | Campo | Comportamento |
|---|---|---|
| `build_native_dispatch_dry_run` | `state_report_path` | Il modulo lo mostrava, il filtro del pannello lo scartava e lo schema lo rifiutava. Ora il percorso esplicito seleziona un report JSON di `build_native_state_report_preview` sotto la cartella di configurazione. Il file deve avere la struttura attesa. Se manca o è errato, l'operazione fallisce. Omettendo il campo si usa l'ultimo report disponibile nella cartella di output. In sua assenza la simulazione mantiene i segnaposto. |
| `export_report` | `plan_path` | Alias di `report_path` per il report da esportare. |
| `build_approved_policy_plan` | `plan_path` | Alias di `report_path` per il report dell'editor delle regole. |
| `build_alexa_yaml_plan` | `plan_path` | Alias di `report_path` per l'analisi YAML. |
| `build_yaml_editor` | `plan_path` | Alias di `report_path` per l'analisi YAML. L'eventuale piano di modifica si indica separatamente con `plan_report_path`. |
| `build_yaml_cleanup_plan` | `plan_path` | Alias di `report_path` per il piano YAML. |
| `build_semantic_yaml_plan` | `plan_path` | Alias di `report_path` per il modello dei dispositivi. |
| `build_approved_yaml_plan` | `plan_path` | Alias di `report_path` per il piano YAML semantico. |
| `apply_alexa_yaml_plan` | `plan_path` | Alias di `report_path` per il piano YAML selezionato. |
| `apply_ha_area_suggestions` | `plan_path` | Alias di `report_path` per le assegnazioni di area proposte. |
| `rename_endpoint`, `add_endpoint_to_group`, `remove_endpoint_from_group`, `delete_endpoint` | `output_dir` | Aggiunto ai quattro moduli come campo avanzato facoltativo. Cambia la cartella di destinazione del report per quella chiamata. Se omesso vale la cartella configurata. |
| `sync_rooms_from_ha_areas` | `ignore_path` | Il servizio confronta direttamente aree e stanze senza applicare le esclusioni, nemmeno quelle predefinite. Il modulo ne avvisa l'utente e non propone questo campo. Lo schema resta compatibile ma un percorso esplicito non vuoto interrompe la chiamata prima della lettura dell'inventario o della modifica dei gruppi. Verificare sempre l'anteprima. |

Delle 14 omissioni iniziali, quattro sono corrette nel modulo. Sui nove servizi con alias il modulo offre solo `report_path` per evitare due selettori equivalenti. Nelle chiamate dirette già esistenti un `plan_path` non vuoto ha precedenza su `report_path`. Resta una sola eccezione tecnica, `ignore_path` sulla sincronizzazione delle stanze. La regressione `test_service_fields.py` verifica l'insieme dei campi, i due percorsi d'ingresso, le proprietà dello stato effettivamente usate e il blocco delle richieste non supportate.
