# Collaudo dei 60 servizi su Home Assistant · Fase 14A

**12 dicembre 2026 · Candidato `0.1.0-beta.1` · Codice `caf3278`.**
HAOS 18.4, Core 2026.12.2 e Alexa Media Player (AMP) 5.24.1 con una sessione
autenticata. Tutti i 51 file installati corrispondevano al pacchetto controllato.

**60 servizi chiamati singolarmente.** 59 hanno prodotto un report JSON
distinto, verificato tramite evento, lettura del file e impronta SHA-256.
Il controller interno della luce composta ha segnalato il rifiuto tramite
evento. La sua anteprima positiva richiede una luce Matter registrata.
I 17 servizi con `execute` sono stati provati con `execute=false` e, dove
previsto, `confirm=false`. Nessuna scrittura su Alexa, attuazione fisica o
prova a voce. I risultati riguardano chiamate dirette di Home Assistant.
Le [prove sui pulsanti](MATRICE_COMANDI_IT.md) hanno un perimetro separato.

| Servizi con possibilità di esecuzione | Riscontro in anteprima |
|---|---|
| 14 con una proposta concreta | 03, 07, 16, 20, 38, 40–43, 45–47, 50 e 58. Alcuni richiedevano dati sintetici. |
| 1 operazione saltata | 44 ha protetto il gruppo con membri. |
| 1 senza destinazioni valide | 48 non ha trovato corrispondenze nei registri locali. |
| 1 bloccato dai prerequisiti | 59 richiede una luce Matter registrata anche per l'anteprima. |

**Prima di applicare un piano** verifica che le voci corrispondano alla tua
selezione. Nelle chiamate dirette una selezione di regole vuota può includere
tutte le proposte. Il laboratorio non replica i dispositivi della casa.
Non usare un piano di questa istanza per ripulire un account condiviso.

## Come leggere la matrice

- La numerazione segue [services.yaml](../custom_components/alexa_surface_manager/services.yaml).
  I numeri nella colonna dello scenario rimandano alle righe che forniscono gli input.
  La colonna dei campi elenca le 252 occorrenze nei moduli HA. Il test copre
  gli scenari indicati, senza esaurire ogni valore o combinazione.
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
- Le impronte errate in 20, 38 e 58 hanno fermato la prova prima della
  creazione di un report (HTTP 500). Le impronte valide hanno consentito
  l'anteprima. Le sorgenti sintetiche sono rimaste invariate.

[Inventario](#inventario) · [Esposizione](#esposizione) · [Analisi](#analisi) ·
[Luci composte](#luci-composte) · [Compatibilità](#compatibilità) ·
[Stanze e piani](#stanze-e-piani) · [Modifiche](#modifiche) ·
[Voce e regole](#voce-e-regole) · [Controller e nomi](#controller-e-nomi) · [Rilievi](#rilievi)

## Inventario

| N. | Servizio | Campi del modulo HA | Prerequisito o prova | HTTP | Esito | Riscontro |
|---|---|---|---|---|---|---|
| 01 | `refresh_inventory` | `output_dir` | AMP autenticato, due letture distinte | 200 | Lettura | Catalogo completo, nessuna pagina residua. Confronto in 04. |
| 02 | `check_alexa_session` | `output_dir` | Sessione AMP disponibile | 200 | Lettura | Amazon ha risposto 200, stato `ok` e zero errori. |
| 03 | `start_discovery` | `skill_id`, `skill_stage`, `request_id`, `pams_partner_id`, `execute`, `confirm`, `output_dir` | Skill fittizia, stage LIVE | 200 | Anteprima | `DRY_RUN` senza errori. Senza Skill ID, `BLOCKED` per `missing_skill_id`. Nessuna ricerca inviata. |
| 04 | `diff_inventory` | `before_path`, `after_path`, `output_dir` | Due percorsi da 01 | 200 | Rilievo | Identità, nomi e appartenenze stabili. Variazioni di alimentazione conteggiate come modifiche ai gruppi. ASM-018. |
| 05 | `build_post_discovery_drift` | `output_dir` | Report 03 e 04 | 200 | Rilievo | `not_applicable` dopo l'anteprima. Una variazione di solo stato su dati sintetici genera un avviso. ASM-018. |
| 06 | `export_report` | `report_path`, `report_prefix`, `format`, `sections`, `output_dir` | JSON con una sezione e una riga di prova | 200 | Esportazione | Riaperti Markdown e CSV, entrambi contengono il valore atteso. |
| 07 | `prune_reports` | `execute`, `confirm`, `keep_latest`, `keep_days`, `prefixes`, `output_dir` | Due file di prova, prefisso dedicato e un file da tenere | 200 | Anteprima | Un candidato, un file conservato, zero cancellazioni. Impronte invariate. |

## Esposizione

| N. | Servizio | Campi del modulo HA | Prerequisito o prova | HTTP | Esito | Riscontro |
|---|---|---|---|---|---|---|
| 08 | `audit_alexa_yaml` | `yaml_path`, `output_dir` | YAML con un master virtuale e un riferimento obsoleto | 200 | Analisi | Due righe, un'entità assente da HA e due assenti dal catalogo. |
| 09 | `build_alexa_yaml_plan` | `report_path`, `output_dir` | Audit 08 | 200 | Piano | Tre azioni da rivedere, nessuna promossa automaticamente. |
| 10 | `build_yaml_editor` | `report_path`, `plan_report_path`, `output_dir` | Audit 08 e piano 09 | 200 | Analisi | Distingue una voce da modificare e un'entità mancante. |
| 11 | `build_yaml_cleanup_plan` | `report_path`, `output_dir` | Piano 09, poi prova errata con 08 | 200 | Rilievo | Due azioni da rivedere. Passando l'audit al posto del piano restituisce zero senza segnalare l'errore. ASM-021. |
| 12 | `build_semantic_yaml_plan` | `report_path`, `output_dir` | Modello 25 | 200 | Piano | Due azioni classificate come sicure sul modello sintetico. |
| 13 | `build_approved_yaml_plan` | `report_path`, `actions`, `approval_note`, `output_dir` | Piano 12 e una selezione esplicita | 200 | Rilievo | Un'azione selezionata. Accetta anche una voce estranea alla fonte. Senza `actions` restituisce 400. ASM-017 e ASM-020. |
| 14 | `render_alexa_yaml` | `report_path`, `output_dir` | Audit 08 | 200 | Anteprima file | Una voce generata e una bloccata. File di origine intatto. |
| 15 | `render_semantic_policy` | `report_path`, `output_dir` | Modello 25 | 200 | Anteprima file | Una voce generata, zero blocchi o avvisi. |
| 16 | `apply_semantic_policy` | `report_path`, `semantic_policy_path`, `execute`, `confirm`, `output_dir` | Risultato 15 e file semantico di prova | 200 | Anteprima | Una differenza, zero modifiche applicate. Impronta invariata. |

## Analisi

| N. | Servizio | Campi del modulo HA | Prerequisito o prova | HTTP | Esito | Riscontro |
|---|---|---|---|---|---|---|
| 17 | `build_voice_ready_report` | `output_dir` | Report della cartella isolata | 200 | Analisi | `critical` per entità non presenti nella seconda istanza. Nessuna fonte mancante nella sintesi. |
| 18 | `build_attention_report` | `output_dir` | Sintesi 17 e fonti disponibili | 200 | Analisi | Stessi totali e gravità di 17, con azioni rapide. Nessuna correzione eseguita. |
| 19 | `run_voice_ready_check` | `output_dir` | Due esecuzioni consecutive in una cartella separata | 200 | Parziale | Prima 21 OK e confronto saltato. Poi 22 OK. Entrambe con 13 passaggi facoltativi indisponibili su 35 e zero errori. |
| 20 | `apply_alexa_yaml_plan` | `report_path`, `expected_source_hash`, `yaml_path`, `actions`, `max_actions`, `execute`, `confirm`, `output_dir` | Piano 13, impronta, file YAML e limite di un'azione | 200 | Anteprima | Una modifica prevista, zero applicate. Impronta errata respinta. Vedi ASM-017. |
| 21 | `list_rooms` | `output_dir` | Inventario Alexa | 200 | Lettura | Elenco dei gruppi con verifica dei nomi duplicati e dei gruppi vuoti. |
| 22 | `build_room_membership_editor` | `output_dir` | Gruppi e membri presenti | 200 | Lettura | Le appartenenze nell'editor coincidono con l'inventario. |
| 23 | `audit_complex_devices` | `output_dir` | Inventario con luci a colori | 200 | Analisi | Classifica le capacità colore e controlla i duplicati logici. |

## Luci composte

| N. | Servizio | Campi del modulo HA | Prerequisito o prova | HTTP | Esito | Riscontro |
|---|---|---|---|---|---|---|
| 24 | `validate_semantic_policy` | `semantic_policy_path`, `output_dir` | File semantico sintetico | 200 | Validazione | Un dispositivo valido, zero errori e avvisi. |
| 25 | `build_semantic_device_model` | `yaml_path`, `scripts_path`, `semantic_policy_path`, `package_paths`, `output_dir` | YAML, script, pacchetto e modello semantico di prova | 200 | Analisi | Un dispositivo da rivedere, due proposte, nessun errore di lettura. |
| 26 | `build_master_feature_wizard` | `report_path`, `output_dir` | Modello 25 | 200 | Analisi | Una scheda da rivedere e due azioni successive. |
| 27 | `build_master_feature_create_plan` | `name`, `master_entity`, `power_entity`, `feature_entity`, `area`, `supported_features`, `verified_matter`, `display_category`, `package_path`, `yaml_path`, `semantic_policy_path`, `output_dir` | Nuovo master, relè e luce virtuali | 200 | Anteprima file | Tre frammenti e un avviso in modalità script. Con Matter obbligatorio il piano è bloccato e non genera frammenti. |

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
| 37 | `build_repair_plan` | `physical_changes`, `domains`, `manufacturer`, `include_snapshot`, `output_dir` | Inventario senza snapshot, poi proposta sintetica di creazione stanza | 200 | Piano | Piano ordinario con rilievi e secondo piano con una singola operazione per 38. |
| 38 | `apply_repair_plan` | `expected_source_hash`, `plan_path`, `report_path`, `sections`, `max_actions`, `allow_delete`, `execute`, `confirm`, `output_dir` | Piano dedicato 37, sezione `physical_changes` e impronta | 200 | Anteprima | Una creazione prevista, zero applicate. Impronta errata respinta. |
| 39 | `build_autofix_plan` | `plan_path`, `report_path`, `include_delete_groups`, `output_dir` | Piano 37, poi piano sintetico con una rinomina | 200 | Piano | Blocca le eliminazioni nel primo. Classifica una rinomina nel secondo. |
| 40 | `apply_autofix_plan` | `plan_path`, `report_path`, `include_manual_review`, `allow_delete_groups`, `max_actions`, `execute`, `confirm`, `output_dir` | Due piani 39, limite di un'azione | 200 | Anteprima | Zero azioni sul piano bloccato, una rinomina simulata sul sintetico. Zero applicazioni. |
| 41 | `rollback_apply_report` | `plan_path`, `report_path`, `sections`, `max_actions`, `execute`, `output_dir` | Report sintetico con una rinomina reversibile | 200 | Anteprima | Prepara una singola operazione inversa. Nessun ripristino eseguito. |

## Modifiche

| N. | Servizio | Campi del modulo HA | Prerequisito o prova | HTTP | Esito | Riscontro |
|---|---|---|---|---|---|---|
| 42 | `rename_endpoint` | `entity_id`, `name`, `endpoint_id`, `manufacturer`, `new_name`, `expected_current_name`, `execute`, `allow_multiple`, `output_dir` | Dispositivo univoco, produttore e nome attuale verificati | 200 | Anteprima | Una riga `DRY_RUN`. Nome invariato al confronto finale. |
| 43 | `rename_group` | `group_name`, `group_id`, `new_name`, `expected_current_name`, `execute`, `output_dir` | Gruppo univoco e nome attuale verificato | 200 | Anteprima | Una riga `DRY_RUN`. Nome invariato. |
| 44 | `delete_group` | `group_name`, `group_id`, `expected_current_name`, `execute`, `confirm`, `output_dir` | Gruppo esistente con membri | 200 | Protezione | `SKIPPED` con `group_not_empty`. Gruppo conservato. Ramo con gruppo vuoto non provato. |
| 45 | `add_endpoint_to_group` | `group_name`, `group_id`, `entity_id`, `name`, `endpoint_id`, `manufacturer`, `execute`, `allow_multiple`, `output_dir` | Dispositivo e gruppo di cui non è membro | 200 | Anteprima | Un'aggiunta simulata, appartenenze invariate. |
| 46 | `remove_endpoint_from_group` | `group_name`, `group_id`, `entity_id`, `name`, `endpoint_id`, `manufacturer`, `execute`, `allow_multiple`, `output_dir` | Appartenenza riscontrata nel catalogo | 200 | Anteprima | Una rimozione simulata, appartenenze invariate. |
| 47 | `delete_endpoint` | `entity_id`, `name`, `endpoint_id`, `manufacturer`, `expected_current_name`, `execute`, `confirm`, `allow_multiple`, `output_dir` | Dispositivo univoco con e senza nome atteso | 200 | Anteprima | Una riga `DRY_RUN` in entrambi i casi. Il modulo impone il nome anche per simulare. ASM-020. |
| 48 | `sync_rooms_from_ha_areas` | `domains`, `manufacturer`, `remove_wrong_groups`, `execute`, `confirm`, `max_actions`, `output_dir` | Registri locali senza corrispondenze, rimozioni disabilitate | 200 | Nessun candidato | Righe con `entity_not_found`, zero operazioni. Percorso di esclusione esplicito rifiutato. |
| 49 | `suggest_ha_areas_from_alexa` | `domains`, `manufacturer`, `output_dir` | Inventario e registri locali | 200 | Nessun candidato | Valutazione eseguita, righe saltate. Nessuna assegnazione utilizzabile in questa installazione. |
| 50 | `apply_ha_area_suggestions` | `report_path`, `actions`, `max_actions`, `execute`, `confirm`, `output_dir` | Report 49, poi proposta di prova su diagnostica HA e area esistente | 200 | Anteprima | Prima zero proposte, poi una valida con precondizioni verificate. Nessun cambio di area. |

## Voce e regole

| N. | Servizio | Campi del modulo HA | Prerequisito o prova | HTTP | Esito | Riscontro |
|---|---|---|---|---|---|---|
| 51 | `build_voice_surface_report` | `domains`, `include_external`, `output_dir` | Catalogo Alexa e stanze | 200 | Analisi | Report per stanza e sezione separata per i dispositivi senza stanza. |
| 52 | `build_voice_command_report` | `commands`, `rooms`, `include_external`, `output_dir` | Comandi predefiniti e stanze | 200 | Simulazione | Distingue avvisi e comandi non applicabili. Nessuna richiesta vocale a un Echo. |
| 53 | `build_homeless_triage` | `include_external`, `ignore_path`, `output_dir` | Dispositivi senza stanza, inclusi quelli esterni | 200 | Analisi | Propone regole di esclusione distinte dalle modifiche ai gruppi. |
| 54 | `validate_policy` | `ignore_path`, `output_dir` | File di esclusioni sintetico con lista vuota | 200 | Validazione | Nessun errore, valore sconosciuto o obsoleto. |
| 55 | `build_policy_editor` | `ignore_path`, `triage_report_path`, `include_suggestions`, `output_dir` | Report 53 e regole 54 | 200 | Analisi | Separa le proposte dalle regole già presenti. Nessun errore di lettura. |
| 56 | `render_policy` | `ignore_path`, `triage_report_path`, `include_suggestions`, `output_dir` | Report 53 e file di regole | 200 | Anteprima file | Genera il contenuto proposto senza duplicati o errori. File invariato. |
| 57 | `build_approved_policy_plan` | `ignore_path`, `report_path`, `entries`, `approval_note`, `output_dir` | Editor 55, poi due proposte sintetiche | 200 | Rilievo | Una scelta esplicita produce una voce. Con una lista vuota o omessa il piano le include entrambe. ASM-016. |
| 58 | `apply_policy` | `report_path`, `expected_source_hash`, `ignore_path`, `execute`, `confirm`, `output_dir` | Piano 57 con una voce, impronta e file isolato | 200 | Anteprima | Una differenza, zero scritture sulla policy. Impronta errata respinta. |

## Controller e nomi

| N. | Servizio | Campi del modulo HA | Prerequisito o prova | HTTP | Esito | Riscontro |
|---|---|---|---|---|---|---|
| 59 | `control_master_light` | `master_entity`, `power_entity`, `feature_entity`, `operation`, `brightness`, `color_temp_kelvin`, `hs_color`, `rgb_color`, `execute`, `confirm` | Tre stati virtuali, prima senza policy e poi con abbinamento valido | 500 | Bloccato | Evento `failed`. Prima `FileNotFoundError`, poi `feature_must_be_registered_matter_light`. Nessun nodo Matter. ASM-019. |
| 60 | `build_rename_advisor` | `manufacturer`, `include_external`, `output_dir` | Due letture, con e senza dispositivi esterni | 200 | Nessun candidato | Nessuna rinomina proposta in entrambi i casi. Manca una prova positiva su un nome problematico. |

## Rilievi

Questi casi sono riproducibili nel candidato esaminato. Le correzioni indicate
sono proposte per il ciclo successivo. I numeri identificano i casi nel registro
di verifica. I casi 016 e 017 riguardano il comportamento delle chiamate dirette
da amministratore. La verifica non dimostra un aggiramento della coda del pannello.

### Scelta e approvazione

- **ASM-016 · Una selezione vuota può approvare tutto (57).** Con due voci
  `suggested` nell'editor, sia `entries=[]` sia l'omissione del campo
  generano un piano con due voci. Passando una sola proposta si ottiene
  una voce. La generazione del piano scrive il report locale. Per la prossima
  revisione richiedere una selezione esplicita e riservare «tutte» a una
  scelta separata. Provare anche un editor privo di suggerimenti.
- **ASM-017 · Azione estranea alla fonte (13 e 20).** Con un piano semantico
  valido, una richiesta di esclusione per un identificativo sintetico
  assente dalla fonte entra fra le azioni sicure. Con l'impronta corretta
  del piano risultante, 20 prevede una modifica. L'impronta garantisce
  l'integrità del file selezionato. Resta da controllare la corrispondenza
  di operazione, destinatario e parametri con la proposta originale prima
  di accettare la selezione. Verificare anche la provenienza delle regole in 57.

### Interpretazione dei risultati

- **ASM-018 · Falso avviso dopo la ricerca (04 e 05).** Le due letture reali
  differivano solo per alimentazione, conteggi acceso/spento e ordine dei
  sottogruppi. Normalizzando l'ordine e ignorando i valori di alimentazione
  la struttura coincide. In una prova separata con due report sintetici,
  una ricerca simulata come riuscita seguita da un solo cambio di `devices_on`
  ha dato `warning` e `drift_total=1`. Separare le variazioni di stato da
  modifiche persistenti a nomi, struttura e appartenenze.
- **ASM-019 · Prerequisiti del controller (59).** Il file mancante e la
  luce non registrata in Matter producono entrambi HTTP 500. Il primo
  evento espone solo il tipo dell'eccezione. Restituire un messaggio
  che indichi quale configurazione manca senza mostrare percorsi privati.
  Conservare il controllo Matter e provare il percorso positivo su hardware.
- **ASM-020 · Obbligatorietà nei moduli (13 e 47).** In 13 il modulo
  non segnala `actions` come obbligatorio. Il servizio rifiuta il campo
  omesso e accetta una lista vuota con zero azioni. In 47 il modulo impone
  `expected_current_name` anche in anteprima. Il servizio lo richiede
  per l'esecuzione. Allineare il primo campo e chiarire il requisito
  condizionale del secondo mantenendo la protezione sulle cancellazioni.
- **ASM-021 · Piano di pulizia apparentemente vuoto (11).** Lo stesso
  riferimento obsoleto dà due proposte usando il piano 09 e zero usando
  per errore l'audit 08. La seconda richiesta riceve 200 senza avviso.
  Verificare il tipo di report prima di presentare un risultato vuoto.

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

Restano aperte le esecuzioni con scrittura, la ricerca reale, l'adozione in
Alexa, le prove hardware e i casi senza candidati. Il [riferimento dei servizi](RIFERIMENTO_SERVIZI_IT.md)
descrive gli input. Il [registro del pannello](VERIFICA_PANNELLO_IT.md)
riporta le prove precedenti.
