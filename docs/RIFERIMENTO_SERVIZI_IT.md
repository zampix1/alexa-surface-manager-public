# Riferimento dei servizi — Alexa Surface Manager

> **Prima di iniziare.** Questa anteprima tecnica è destinata alle prove in
> un ambiente isolato. Parti dall'inventario e confronta i dati prima di
> intervenire. La [revisione del pannello](VERIFICA_PANNELLO_IT.md) e la
> [matrice dei servizi](MATRICE_COMANDI_IT.md) descrivono le prove locali.

> **Versione:** `0.1.0-beta.2` · **Dominio:** `alexa_surface_manager` · **60 servizi.**
> Questo è un **riferimento tecnico**, non una copia del manuale utente. Prima di usarlo leggi
> [docs/MANUALE_UTENTE_IT.md](MANUALE_UTENTE_IT.md) (pannello, modello di sicurezza, casi pratici, workflow).
> Contratto di installazione e ciclo di vita: [docs/INSTALLATION_CONTRACT.md](INSTALLATION_CONTRACT.md).
> Migrazione dal dominio legacy (storica): [MIGRATION.md](../MIGRATION.md).

---

## 1. Come leggere il riferimento

Ogni servizio ha una scheda compatta. I campi ricorrenti:
- **Classe** — LW (scrive report), PX (anteprima/staging), MUT (mutazione). La classe RO (sola lettura senza file) è **vuota**.
- **Esterno** — effetto fuori da ASM: `nessuno` · `Alexa lettura` · `Alexa mutazione` · `HA mutazione`.
- **Locale** — effetto sul disco: `scrittura report` · `artefatto staging/editor` · `scrittura file protetto` · `cancellazione file`.
- **Gate reale** — cosa serve per un effetto reale: `nessuno` · `anteprima/dry-run` · `execute` · `execute+confirm` · `expected_source_hash opzionale` · `gate più severo solo nel pannello`.
- **Recupero** — `nessun recupero necessario` · `azione inversa` · `rollback_apply_report` · `ri-sincronizzazione manuale` · `ripristino .bak` · `irreversibile`.

Tutte le schede usano il **dominio corrente** `alexa_surface_manager.<servizio>`. Prima di usare un esempio YAML, sostituisci i nomi, i percorsi e i segnaposto con i valori della tua configurazione. Per selezionare un report indica il percorso sotto la cartella di configurazione di HA. Il parametro facoltativo `output_dir` indica la cartella dei report sotto `<config>`. Vale `alexa_surface_manager` salvo diversa configurazione. Il controller della luce composta non lo accetta.

## 2. Modello di rischio/effetto (totali verificati)

| Classe | N. | Significato |
|---|---|---|
| **RO** | **0** | Sola lettura senza alcun file — **nessun servizio** rientra qui |
| **LW** | **25** | Legge/consulta e scrive un **report** locale; nessuna mutazione |
| **PX** | **18** | Produce un **artefatto di anteprima/staging**; nessuna mutazione reale |
| **MUT** | **17** | Può mutare **Alexa / Home Assistant / file protetti** o **cancellare report** |
| **Totale** | **60** | |

> Gli strumenti di analisi producono report o artefatti locali. Il controllo runtime della luce composta non scrive file: pubblica un evento di esito e, solo con conferma, comanda le entità HA dichiarate.

## 3. Regole di sicurezza delle chiamate di servizio

- **`execute` è predefinito a `false`** su tutti i servizi mutanti: senza `execute: true` resta una prova a vuoto.
- **`confirm` NON è universale.** Lo richiedono i piani apply, le eliminazioni, discovery, prune, sync stanze e aree HA, controllo della luce composta; **non** lo richiedono rinomina, appartenenza gruppi e `rollback_apply_report`.
- **Impronta del report sorgente.** `expected_source_hash` è facoltativo per `apply_policy`, `apply_alexa_yaml_plan` e i piani ordinari di `apply_repair_plan`. È obbligatorio per eseguire `physical_changes`. Se lo SHA-256 fornito è errato, l'API REST di HA risponde con **HTTP 400** prima di modificare la destinazione.
- **Backup dei file protetti.** Prima di sovrascrivere un file, ASM ne salva una copia `.bak_...` con un nome univoco e gli stessi byte. Il ripristino è manuale. Un file creato da zero non ha una copia precedente.
- **Ripristino.** Verifica le azioni reversibili nel gruppo 9 e nella matrice finale.

## 4. Autorizzazioni e conferma

Il pannello e le chiamate dei servizi con un utente HA richiedono un
amministratore attivo. I contesti interni di Home Assistant senza utente
restano utilizzabili dalle automazioni. Un contesto mancante viene rifiutato.
La selezione di Alexa Media Player deve individuare un solo account.

La coda permette l'esecuzione di `rename_endpoint`, `rename_group`,
`add_endpoint_to_group` e `remove_endpoint_from_group`. Occorrono un
piano corrente di massimo 24 ore, un'anteprima valida per cinque minuti,
`EXECUTE` e la conferma finale. L'anteprima è monouso e vincolata
all'amministratore, all'account, alla proposta e al destinatario.

**Gestisci un dispositivo Alexa** usa `build_rename_advisor` per la rinomina
e `build_room_membership_editor` per le stanze. Il parametro `device_change`
appartiene alla richiesta del pannello. I moduli dei servizi HA restano
invariati. Nello spostamento il pannello prepara due azioni. Prima di
eseguire la rimozione, il servizio verifica di nuovo che il dispositivo
sia presente sia nella stanza iniziale sia nella destinazione.

Per gli inventari estesi il pannello usa una lettura amministrativa
di `panel-data` con `inventory_page` (da zero), `file` e `revision`.
Ogni risposta contiene al massimo 250 righe per elenco. Il pannello
verifica la revisione, le identità mascherate e le appartenenze prima
di consentire le modifiche. I filtri restano nel browser. Questa lettura
non aggiunge servizi HA e non richiama Alexa per ogni pagina.

La ricerca locale mostra 50 risultati alla volta. Un ID HA esatto ha
la precedenza sui nomi e sugli alias. **Solo nomi duplicati** evidenzia
possibili omonimie. Se i selettori non distinguono un dispositivo, il pannello
ne disabilita la scelta. Dopo una modifica, controlla l’inventario aggiornato.

Le chiamate dirette usano i campi del singolo servizio. Le voci **Gate reale**
descrivono questi requisiti aggiuntivi. I pulsanti del pannello che producono
anteprime di file o ripristini restano limitati alla simulazione.

## 5. Artefatti: report, anteprima, apply, rollback

- **Report** (LW). Raccoglie i risultati di un controllo. Il prefisso può differire dal nome del servizio, per esempio `inventory_*` per `refresh_inventory`.
- **Anteprima/staging** (PX): piano/editor/render che prepara una futura mutazione, senza scrivere sul file reale.
- **Report di esecuzione** (MUT). Conservalo per la verifica. `rollback_apply_report` legge le azioni reversibili dei piani eseguiti. Per le singole operazioni della coda prepara una nuova modifica inversa.
- **Report di rollback**: esito del ripristino.
Tutti i report contengono dati reali non mascherati: **non condividerli grezzi** (vedi manuale §19).

---

# Gruppo 1 — Diagnostica e salute

### `check_alexa_session` — Controllo sessione Alexa
- **Scopo:** verifica che la sessione Alexa (via AMP) sia ancora valida. **Quando:** all'inizio di ogni sessione o se sospetti che AMP sia scaduto. **Pannello:** Stato (sola lettura).
- **Classe:** LW · **Esterno:** Alexa lettura · **Locale:** scrittura report.
- **Campi:** nessuno obbligatorio; opzionali: `output_dir`. **Default/dry-run:** legge e scrive il report; nessuna nozione di dry-run. **Gate reale:** nessuno · **confirm:** no · **hash:** no.
- **Output:** report di stato sessione. **Bersaglio reale:** nessuno. **Verifica:** l'esito mostra sessione valida. **Recupero:** non necessario. **Irreversibile:** no. **Rifiuti comuni:** sessione AMP non valida → errore sanificato che invita a ri-autenticare AMP. **Nota:** è la prima diagnosi da eseguire sempre.
```yaml
service: alexa_surface_manager.check_alexa_session
```

### `audit_alexa_to_ha` — Confronto Alexa ↔ Home Assistant
- **Scopo:** confronta ciò che espone Alexa con Home Assistant e produce il report delle differenze. **Quando:** quando Alexa e HA sembrano non concordare. **Pannello:** Stato/Applica.
- **Classe:** LW · **Esterno:** Alexa lettura (+ lettura HA) · **Locale:** scrittura report.
- **Campi:** opzionali utili: `domains` (default vuoto = tutti), `manufacturer` (default `""`), `include_external` (default `true`), `ignore_path`. **Default/dry-run:** solo lettura. **Gate reale:** nessuno · **confirm:** no · **hash:** no.
- **Output:** report di audit. **Bersaglio:** nessuno. **Verifica:** rileggi l'elenco differenze. **Recupero:** non necessario. **Irreversibile:** no. **Rifiuti:** sessione non valida. **Nota:** punto di partenza per capire se un problema è lato Alexa o HA.
```yaml
service: alexa_surface_manager.audit_alexa_to_ha
data:
  include_external: true
```

### `build_attention_report` — Report attenzione
- **Scopo:** raccoglie in un unico report i problemi da sistemare, in ordine di priorità. **Quando:** controllo quotidiano/settimanale. **Pannello:** Stato.
- **Classe:** LW · **Esterno.** Nessuna richiesta ad Alexa, usa i report locali · **Locale:** scrittura report.
- **Campi:** solo `output_dir`. **Gate reale:** nessuno · **confirm:** no · **hash:** no.
- **Output:** report attenzione. **Bersaglio:** nessuno. **Verifica:** apri il report in Applica/Storico. **Recupero:** non necessario. **Irreversibile:** no. **Nota:** esegui una nuova analisi per aggiornare i dati di partenza.
```yaml
service: alexa_surface_manager.build_attention_report
```

---

# Gruppo 2 — Inventario e drift

### `refresh_inventory` — Aggiorna inventario
- **Scopo:** rilegge dispositivi, stanze e associazioni dall'account Alexa e scrive la fotografia (`inventory_*.json`). **Quando:** prima di decidere o dopo un cambiamento. **Pannello:** Inventario.
- **Classe:** LW · **Esterno:** Alexa lettura · **Locale:** scrittura report.
- **Campi:** solo `output_dir`. **Gate reale:** nessuno · **confirm:** no · **hash:** no.
- **Output:** report inventario `inventory_*`. **Bersaglio:** nessuno (nessuna mutazione Alexa). **Verifica:** i conteggi corrispondono alle attese. **Recupero:** non necessario. **Irreversibile:** no. **Rifiuti:** sessione non valida, inventario parziale con throttling. **Nota:** aggiornare l'inventario **non** modifica Alexa.
```yaml
service: alexa_surface_manager.refresh_inventory
```

### `diff_inventory` — Differenze tra inventari
- **Scopo:** confronta due versioni dell'elenco dispositivi e ne evidenzia le differenze. **Quando:** per capire cosa è cambiato tra due fotografie. **Pannello:** Inventario.
- **Classe:** LW · **Esterno:** nessuno (confronta report esistenti) · **Locale:** scrittura report.
- **Campi:** opzionali `before_path`, `after_path` (percorsi report; se omessi usa gli ultimi disponibili). **Gate reale:** nessuno · **confirm:** no · **hash:** no.
- **Risultato.** `groups_changed` indica variazioni strutturali dei gruppi. Le sole variazioni di alimentazione e dei conteggi acceso/spento compaiono in `group_state_changes`. L'ordine dei sottogruppi è irrilevante.
```yaml
service: alexa_surface_manager.diff_inventory
data:
  before_path: inventory_prima.json
  after_path: inventory_dopo.json
```

### `build_post_discovery_drift` — Drift post-discovery
- **Scopo.** Verifica le differenze dopo la ricerca dei dispositivi. Aggiorna l'inventario ed esegui `diff_inventory` prima di questo controllo in **Inventario**.
- **Classe:** LW · **Esterno:** nessuno (legge i report locali) · **Locale:** scrittura report.
- **Campi:** solo `output_dir`. **Gate reale:** nessuno · **confirm:** no · **hash:** no.
- **Risultato.** Le sole variazioni di alimentazione dei gruppi non aumentano il conteggio delle differenze strutturali (`drift_total`).
```yaml
service: alexa_surface_manager.build_post_discovery_drift
```

### `start_discovery` — Avvia ricerca dispositivi (Amazon)

In **Strumenti avanzati** apri il modulo di ricerca e inserisci lo Skill ID. Nel pannello si può soltanto simulare la richiesta. Verifica l'adozione con un nuovo inventario.

- **Scopo:** chiede ad Amazon di avviare una nuova ricerca dei dispositivi. **Quando:** un dispositivo nuovo non compare e serve la discovery lato Amazon. **Pannello.** Strumenti avanzati, solo anteprima.
- **Classe:** **MUT** · **Esterno:** **Alexa mutazione (lato Amazon)** · **Locale:** scrittura report.
- **Campi.** Indica `skill_id` anche in anteprima. Senza questo valore ASM restituisce `BLOCKED` con motivo `missing_skill_id`. Sono facoltativi `skill_stage` (predefinito `LIVE`), `request_id` e `pams_partner_id`. Per eseguire servono `execute: true` e `confirm: true`.
- **Output:** report discovery. **Bersaglio reale:** ricerca dispositivi **lato Amazon**. **Verifica:** `build_post_discovery_drift` / `refresh_inventory`. **Recupero:** **irreversibile — nessun rollback** (operazione Amazon). **Irreversibile:** **sì.** **Rifiuti:** `execute` senza `confirm` → bloccato (`execute_requires_confirm_true`). **Nota:** non annullabile; usala solo se davvero necessaria.
```yaml
# Sostituisci il segnaposto con l'ID della skill.
service: alexa_surface_manager.start_discovery
data:
  skill_id: "<id_della_skill>"
  execute: false
```

### `build_rename_advisor` — Consulente di rinomina
- **Scopo:** propone nomi più riconoscibili dalla voce per i dispositivi Alexa. **Quando:** in caso di nomi ambigui o doppioni. **Pannello:** Inventario/Voce.
- **Classe:** LW · **Esterno:** Alexa lettura · **Locale:** scrittura report.
- **Campi:** opzionali `manufacturer` (default `""`), `include_external` (default `false`). **Gate reale:** nessuno · **confirm:** no · **hash:** no.
- **Output:** report con proposte. **Bersaglio:** nessuno (solo proposte). **Verifica:** leggi le proposte. **Recupero:** non necessario. **Irreversibile:** no. **Nota:** le proposte si applicano poi con `rename_endpoint`/`rename_group`.
```yaml
service: alexa_surface_manager.build_rename_advisor
```

---

# Gruppo 3 — Voce e prontezza

### `run_voice_ready_check` — Analizza nomi e stanze
- **Scopo.** Confronta inventario, stanze e nomi. Simula le associazioni vocali senza comandare i dispositivi.
- **Accesso.** LW, lettura Alexa e scrittura locale dei report. Accetta `output_dir`. In Panoramica corrisponde ad **Aggiorna analisi**.
- **Risultato.** Su 35 passi, `counts.completed` indica i gestori terminati. Leggi separatamente `ok`, `errors`, `skipped`, `blocked` e `optional_unavailable`. Per compatibilità resta `legacy_counts`. Senza `alexa.yaml` i riepiloghi restano disponibili con copertura parziale. Un file malformato è un errore.

```yaml
service: alexa_surface_manager.run_voice_ready_check
```

### `build_voice_ready_report` — Report prontezza vocale
- **Scopo:** riassume i controlli vocali già eseguiti. **Quando:** verifica settimanale. **Pannello:** Voce/YAML.
- **Classe:** LW · **Esterno.** Nessuna richiesta ad Alexa, usa i report locali · **Locale:** scrittura report. **Campi:** solo `output_dir`. **Gate reale:** nessuno · **confirm:** no · **hash:** no.
- **Output:** report. **Bersaglio:** nessuno. **Verifica:** leggi il report. **Recupero:** non necessario. **Irreversibile:** no.
```yaml
service: alexa_surface_manager.build_voice_ready_report
```

### `build_voice_command_report` — Report comandi vocali
- **Scopo:** simula l'abbinamento fra frasi, gruppi e dispositivi e segnala le ambiguità. **Quando:** per individuare possibili conflitti per stanza. **Pannello:** Voce/YAML.
- **Classe:** LW · **Esterno:** Alexa lettura · **Locale:** scrittura report. **Campi opzionali:** `commands` (default lista standard), `rooms` (default tutte), `include_external` (default `true`). **Gate reale:** nessuno · **confirm:** no · **hash:** no.
- **Output:** report. **Bersaglio:** nessuno. **Verifica:** leggi il report. **Recupero:** non necessario. **Irreversibile:** no.
```yaml
service: alexa_surface_manager.build_voice_command_report
```

### `build_voice_surface_report` — Report superfici vocali
- **Scopo:** stima la copertura dei comandi vocali sulla base dell’inventario. **Quando:** per capire la copertura vocale. **Pannello:** Voce/YAML.
- **Classe:** LW · **Esterno:** Alexa lettura · **Locale:** scrittura report. **Campi opzionali:** `domains` (default domini vocali), `include_external` (default `true`). **Gate reale:** nessuno · **confirm:** no · **hash:** no.
- **Output:** report. **Bersaglio:** nessuno. **Verifica:** leggi il report. **Recupero:** non necessario. **Irreversibile:** no.
```yaml
service: alexa_surface_manager.build_voice_surface_report
```

---

# Gruppo 4 — Stanze e gruppi

### `list_rooms` — Elenco stanze/gruppi
- **Scopo:** mostra stanze e gruppi presenti nell'account Alexa. **Quando:** per consultare la struttura o verificare dopo un cambio. **Pannello:** Stanze/Inventario.
- **Classe:** LW · **Esterno:** Alexa lettura · **Locale:** scrittura report. **Campi:** solo `output_dir`. **Gate reale:** nessuno · **confirm:** no · **hash:** no.
- **Output:** report stanze. **Bersaglio:** nessuno. **Verifica:** leggi l'elenco. **Recupero:** non necessario. **Irreversibile:** no. **Nota:** è la verifica giusta dopo mutazioni di appartenenza/gruppi.
```yaml
service: alexa_surface_manager.list_rooms
```

### `build_room_membership_editor` — Editor appartenenza stanze
- **Scopo:** prepara l'elenco modificabile dei dispositivi assegnati a ogni stanza. **Quando:** prima di riorganizzare le stanze. **Pannello:** Stanze (anteprima).
- **Classe:** PX · **Esterno:** Alexa lettura · **Locale:** artefatto staging/editor. **Campi:** solo `output_dir`. **Gate reale:** anteprima/dry-run · **confirm:** no · **hash:** no.
- **Output:** artefatto editor. **Bersaglio:** nessuno (staging). **Verifica:** apri l'editor. **Recupero:** non necessario. **Irreversibile:** no.
```yaml
service: alexa_surface_manager.build_room_membership_editor
```

### `build_room_assignment_editor` — Editor assegnazione stanze
- **Scopo:** propone a quali stanze assegnare i dispositivi non ancora sistemati. **Quando:** con dispositivi senza stanza. **Pannello:** Stanze (anteprima).
- **Classe:** PX · **Esterno:** Alexa lettura (+ HA) · **Locale:** artefatto staging. **Campi opzionali:** `domains`, `manufacturer` (default `""`), `include_external` (default `false`), `ignore_path`. **Gate reale:** anteprima/dry-run · **confirm:** no · **hash:** no.
- **Output:** artefatto editor. **Bersaglio:** nessuno. **Verifica:** apri l'artefatto. **Recupero:** non necessario. **Irreversibile:** no.
```yaml
service: alexa_surface_manager.build_room_assignment_editor
```

### `build_homeless_triage` — Triage dispositivi senza stanza
- **Scopo:** esamina i dispositivi senza stanza e suggerisce dove collocarli. **Quando:** quando ci sono dispositivi "homeless". **Pannello:** Stanze.
- **Classe:** LW · **Esterno:** Alexa lettura · **Locale:** scrittura report. **Campi opzionali:** `include_external` (default `true`), `ignore_path`. **Gate reale:** nessuno · **confirm:** no · **hash:** no.
- **Output:** report triage. **Bersaglio:** nessuno. **Verifica:** leggi i suggerimenti. **Recupero:** non necessario. **Irreversibile:** no.
```yaml
service: alexa_surface_manager.build_homeless_triage
```

### `build_room_sync_plan` — Piano allineamento stanze
- **Scopo:** propone le modifiche per allineare le stanze Alexa alle aree HA, senza applicarle. **Quando:** prima di un `sync_rooms_from_ha_areas`. **Pannello:** Stanze (anteprima).
- **Classe:** PX · **Esterno:** Alexa lettura (+ HA) · **Locale:** artefatto staging. **Campi opzionali:** `domains`, `manufacturer`, `include_external` (default `false`), `include_empty_groups` (default `false`), `ignore_path`. **Gate reale:** anteprima/dry-run · **confirm:** no · **hash:** no.
- **Output:** piano con azioni sicure/da verificare/bloccate. **Bersaglio:** nessuno. **Verifica:** leggi le sezioni del piano. **Recupero:** non necessario. **Irreversibile:** no.
```yaml
service: alexa_surface_manager.build_room_sync_plan
```

### `suggest_ha_areas_from_alexa` — Suggerisci aree HA
- **Scopo:** suggerisce aree di Home Assistant basandosi sulle stanze Alexa, senza modificare nulla. **Quando:** prima di `apply_ha_area_suggestions`. **Pannello:** Stanze (anteprima).
- **Classe:** PX · **Esterno:** Alexa lettura (+ HA) · **Locale:** artefatto staging. **Campi opzionali:** `domains`, `manufacturer` (default `Home Assistant`). **Gate reale:** anteprima/dry-run · **confirm:** no · **hash:** no.
- **Verifica.** Controlla che la stanza corrisponda a una sola area HA. Se più aree condividono il nome della stanza, verifica `room_name_map` e ricalcola i suggerimenti prima di applicare modifiche.
```yaml
service: alexa_surface_manager.suggest_ha_areas_from_alexa
```

### `sync_rooms_from_ha_areas` — Allinea stanze Alexa alle aree HA

La sincronizzazione confronta stanze e aree senza applicare le esclusioni di `ignore.yaml`. Ometti `ignore_path`. Con un valore non vuoto, l'API REST di HA risponde con **HTTP 400** anche in anteprima. Rivedi ogni riga prima di confermare.

- **Scopo:** allinea l'appartenenza dei gruppi Alexa alle aree HA. **Quando:** dopo aver rivisto un piano stanze. **Pannello:** Stanze (solo anteprima).
- **Classe:** **MUT** · **Esterno:** **Alexa mutazione (solo appartenenza gruppi ADD/REMOVE)** · **Locale:** scrittura report.
- **Campi opzionali:** `remove_wrong_groups` (default `false`), `domains`, `manufacturer` (default `Home Assistant`), `max_actions` (default 50). **Esecuzione.** Servono `execute: true` e `confirm: true`. Entrambi sono disattivati per impostazione predefinita. Nessun controllo tramite hash.
- **Verifica e recupero.** Controlla i membri dei gruppi con `list_rooms`. Per annullare una modifica prepara manualmente l’azione inversa. La sincronizzazione può aggiungere e rimuovere membri. I gruppi e i loro nomi rimangono invariati.
```yaml
# Dopo aver rivisto il report di build_room_sync_plan
service: alexa_surface_manager.sync_rooms_from_ha_areas
data:
  execute: false
```

### `apply_ha_area_suggestions` — Applica aree a Home Assistant
- **Scopo:** applica i suggerimenti di area alle entità di Home Assistant. **Quando:** dopo aver rivisto `suggest_ha_areas_from_alexa`. **Pannello:** Stanze (solo anteprima).
- **Classe:** **MUT** · **Esterno:** **Home Assistant mutazione (area entità)** — **non** Alexa · **Locale:** scrittura report.
- **Campi:** `execute` (default `false`), `confirm` (default `false`); opzionali: `plan_path`, `report_path`, `actions` (default `["suggest_set_area"]`), `max_actions` (default 50). **Gate reale:** **execute + confirm** · **confirm:** **sì** · **hash:** no.
- **Verifica e recupero.** Controlla l'area in HA e conserva il **report di esecuzione**. Per ripristinare l'area precedente di un'entità, passa quel report a `rollback_apply_report`. Verifica l'anteprima e approva il ripristino prima di eseguirlo.
```yaml
# Dopo aver rivisto il report di suggest_ha_areas_from_alexa
service: alexa_surface_manager.apply_ha_area_suggestions
data:
  report_path: suggest_ha_areas_from_alexa_esempio.json
  execute: false
```

---

# Gruppo 5 — Esposizione `alexa.yaml`

### `audit_alexa_yaml` — Audit esposizione
- **Scopo:** controlla la configurazione `alexa.yaml` che decide cosa vede Alexa. **Quando:** con voci orfane o esposizione sospetta. **Pannello:** Voce/YAML.
- **Classe:** LW · **Esterno:** Alexa lettura · **Locale:** scrittura report. **Campi opzionali:** `yaml_path` (default `alexa.yaml`). **Gate reale:** nessuno · **confirm:** no · **hash:** no.
- **Output:** report audit. **Bersaglio:** nessuno (non tocca `alexa.yaml`). **Verifica:** rileggi il report. **Recupero:** non necessario. **Irreversibile:** no.
```yaml
service: alexa_surface_manager.audit_alexa_yaml
data:
  yaml_path: alexa.yaml
```

### `build_yaml_editor` — Editor esposizione
- **Scopo:** prepara l'elenco modificabile dei dispositivi esposti o nascosti ad Alexa. **Quando:** prima di costruire un piano. **Pannello:** Voce/YAML (anteprima).
- **Classe:** PX · **Esterno:** Alexa lettura · **Locale:** artefatto staging. **Campi opzionali:** `plan_path`, `report_path`, `plan_report_path`. **Gate reale:** anteprima/dry-run · **confirm:** no · **hash:** no.
- **Output:** artefatto editor. **Bersaglio:** nessuno. **Verifica:** apri l'editor. **Recupero:** non necessario. **Irreversibile:** no.
```yaml
service: alexa_surface_manager.build_yaml_editor
```

### `build_alexa_yaml_plan` — Piano esposizione
- **Scopo:** propone modifiche alla configurazione di esposizione, senza applicarle. **Quando:** dopo l'editor. **Pannello:** Voce/YAML (anteprima).
- **Classe:** PX · **Esterno:** Alexa lettura · **Locale:** artefatto staging. **Campi opzionali:** `plan_path`, `report_path`. **Gate reale:** anteprima/dry-run · **confirm:** no · **hash:** no.
- **Output:** piano. **Bersaglio:** nessuno. **Verifica:** leggi il piano. **Recupero:** non necessario. **Irreversibile:** no.
```yaml
service: alexa_surface_manager.build_alexa_yaml_plan
```

### `build_yaml_cleanup_plan` — Piano pulizia esposizione
- **Scopo:** propone la rimozione delle voci di configurazione non più valide. **Quando:** con voci orfane. **Pannello:** Voce/YAML (anteprima).
- **Classe:** PX · **Esterno:** nessuno · **Locale:** piano di pulizia. **Campi opzionali:** `plan_path`, `report_path`. **Gate reale:** anteprima/dry-run · **confirm:** no · **hash:** no.
- **Fonte obbligatoria.** Genera prima un piano con `build_alexa_yaml_plan`. ASM usa l'ultimo piano se ometti il percorso e rifiuta il report di `audit_alexa_yaml`.
```yaml
service: alexa_surface_manager.build_yaml_cleanup_plan
```

### `build_semantic_yaml_plan` — Piano YAML semantico
- **Scopo:** propone la configurazione di esposizione per i dispositivi con più funzioni. **Quando:** con dispositivi complessi. **Pannello:** Voce/YAML (anteprima).
- **Classe:** PX · **Esterno:** Alexa lettura · **Locale:** artefatto staging. **Campi opzionali:** `plan_path`, `report_path`. **Gate reale:** anteprima/dry-run · **confirm:** no · **hash:** no.
- **Output:** piano. **Bersaglio:** nessuno. **Verifica:** leggi il piano. **Recupero:** non necessario. **Irreversibile:** no.
```yaml
service: alexa_surface_manager.build_semantic_yaml_plan
```

### `build_approved_yaml_plan` — Piano esposizione approvato
- **Scopo:** trasforma le modifiche selezionate in un piano approvato pronto da applicare. **Quando:** dopo aver scelto le azioni nell'editor. **Pannello:** Voce/YAML (anteprima).
- **Classe:** PX · **Esterno:** nessuno · **Locale:** artefatto staging. **Campi:** **obbligatorio `actions`** (lista di azioni selezionate); opzionali `plan_path`, `report_path`, `approval_note`. **Gate reale:** anteprima/dry-run · **confirm:** no · **hash:** no.
- **Selezione obbligatoria.** In `actions` inserisci almeno una proposta da `safe_actions` o `manual_review_actions` del piano sorgente. Copia `service` e l'intero oggetto `data`, inclusi i parametri annidati. ASM rifiuta l'intera selezione se una voce è estranea, alterata, duplicata, ambigua o bloccata.
- **Risultato.** ASM salva un piano senza modificare `alexa.yaml`. Sostituisci i dati di esempio con quelli del tuo piano. Se ometti il percorso, la fonte è l'ultimo piano di `build_semantic_yaml_plan`.
```yaml
service: alexa_surface_manager.build_approved_yaml_plan
data:
  actions:
    - service: yaml_add_include_entity
      data:
        entity_id: light.example
```

### `render_alexa_yaml` — Anteprima file `alexa.yaml`
- **Scopo:** genera l'anteprima del file di configurazione risultante, senza scriverlo. **Quando:** ultimo controllo prima di applicare. **Pannello:** Voce/YAML (anteprima).
- **Classe:** PX · **Esterno:** nessuno · **Locale:** artefatto staging. **Campi opzionali:** `report_path`. **Gate reale:** anteprima/dry-run · **confirm:** no · **hash:** no.
- **Output:** anteprima file. **Bersaglio:** nessuno (non scrive `alexa.yaml`). **Verifica:** leggi l'anteprima. **Recupero:** non necessario. **Irreversibile:** no.
```yaml
service: alexa_surface_manager.render_alexa_yaml
```

### `apply_alexa_yaml_plan` — Applica piano esposizione
- **Scopo:** applica il piano di esposizione approvato scrivendo `alexa.yaml`. **Quando:** dopo revisione e anteprima. **Pannello:** Applica (solo anteprima).
- **Classe:** **MUT** · **Esterno:** nessuno (effetto indiretto su Alexa via file) · **Locale:** **scrittura file protetto** (`alexa.yaml`) + report.
- **Selezione.** Se ometti `actions` o la lista è vuota, ASM usa le `safe_actions` del piano. Puoi simulare le proposte di `manual_review_actions`. Per eseguirle, genera prima un piano approvato con `build_approved_yaml_plan` e usa quel piano.
- **Campi:** `execute` (default `false`), `confirm` (default `false`); **`expected_source_hash` (opzionale, accettato)**; opzionali `plan_path`, `report_path`, `yaml_path` (default `""`), `actions` (default `[]`), `max_actions` (default 10). **Default/dry-run:** senza `execute` calcola solo il diff. **Gate reale:** **execute + confirm** (+ hash opzionale) · **confirm:** **sì** · **hash:** **opzionale** (se passato e non combacia → rifiuto prima della scrittura).
- **Controlli.** Rivedi le differenze e `recommended_expected_source_hash` nell'anteprima. Un'impronta errata produce HTTP 400 via REST. Dopo l'esecuzione verifica con `audit_alexa_yaml`. Per ripristinare `alexa.yaml` copia manualmente il backup indicato da `backup_path`.
```yaml
# Anteprima del piano selezionato
service: alexa_surface_manager.apply_alexa_yaml_plan
data:
  execute: false
  # expected_source_hash: "<sha256_del_piano_approvato>"
```

---

# Gruppo 6 — Policy e dispositivi semantici

### `validate_policy` — Valida policy di esclusione
- **Scopo:** controlla che le regole di esclusione (`ignore.yaml`) siano valide e coerenti. **Quando:** dopo aver modificato la policy. **Pannello:** Strumenti/Voce.
- **Classe:** LW · **Esterno:** nessuno · **Locale:** scrittura report. **Campi opzionali:** `ignore_path`. **Gate reale:** nessuno · **confirm:** no · **hash:** no.
- **Output:** report di validazione. **Bersaglio:** nessuno. **Verifica:** rileggi l'esito. **Recupero:** non necessario. **Irreversibile:** no.
```yaml
service: alexa_surface_manager.validate_policy
```

### `build_policy_editor` — Editor policy
- **Scopo:** prepara l'elenco modificabile delle regole di esclusione. **Quando:** prima di modificare `ignore.yaml`. **Pannello:** Voce/Strumenti (anteprima).
- **Classe:** PX · **Esterno:** Alexa lettura · **Locale:** artefatto staging. **Campi opzionali:** `ignore_path`, `triage_report_path`, `include_suggestions` (default `true`). **Gate reale:** anteprima/dry-run · **confirm:** no · **hash:** no.
- **Output:** artefatto editor. **Bersaglio:** nessuno. **Verifica:** apri l'editor. **Recupero:** non necessario. **Irreversibile:** no.
```yaml
service: alexa_surface_manager.build_policy_editor
```

### `render_policy` — Anteprima file policy
- **Scopo:** genera l'anteprima del file delle regole, senza scriverlo. **Quando:** prima di applicare la policy. **Pannello:** Voce/Strumenti (anteprima).
- **Classe:** PX · **Esterno:** nessuno · **Locale:** artefatto staging. **Campi opzionali:** `ignore_path`, `triage_report_path`, `include_suggestions` (default `true`). **Gate reale:** anteprima/dry-run · **confirm:** no · **hash:** no.
- **Output:** anteprima file. **Bersaglio:** nessuno. **Verifica:** leggi l'anteprima. **Recupero:** non necessario. **Irreversibile:** no.
```yaml
service: alexa_surface_manager.render_policy
```

### `build_approved_policy_plan` — Piano policy approvato

Usa **Scegli le regole** e seleziona le proposte dello stesso report. **Approva regole** salva il piano. Solo l'esecuzione di `apply_policy` modifica `ignore.yaml`.

- **Scopo:** trasforma le regole confermate in un piano pronto da applicare. **Quando:** dopo la scelta nell'editor. **Pannello:** Voce/Strumenti (anteprima).
- **Classe:** PX · **Esterno:** nessuno · **Locale:** artefatto staging. **Campi opzionali:** `ignore_path`, `plan_path`, `report_path`, `approval_note`. **Gate reale:** anteprima/dry-run · **confirm:** no · **hash:** no.
- **Selezione obbligatoria.** `entries` deve contenere almeno una voce. Ogni coppia `key` e `value` deve corrispondere a una sola riga con stato `suggested`. ASM rifiuta selezioni vuote, duplicate, ambigue o estranee al report. Se ometti il percorso, ASM usa l'ultimo report di `build_policy_editor`. Sostituisci i valori di esempio con quelli del tuo report.
```yaml
service: alexa_surface_manager.build_approved_policy_plan
data:
  entries:
    - key: homeless_names
      value: Esempio Lampada
```

### `apply_policy` — Applica policy di esclusione
- **Scopo:** applica le regole di esclusione approvate scrivendo `ignore.yaml`. **Quando:** dopo revisione e anteprima. **Pannello:** Applica (solo anteprima).
- **Classe:** **MUT** · **Esterno:** nessuno · **Locale:** **scrittura file protetto** (`ignore.yaml`) + report.
- **Campi:** `execute` (default `false`), `confirm` (default `false`); **`expected_source_hash` (opzionale, accettato)**; opzionali `report_path`, `ignore_path`. **Gate reale:** **execute + confirm** (+ hash opzionale) · **confirm:** **sì** · **hash:** **opzionale**.
- **Controlli.** Rivedi `recommended_expected_source_hash` nell'anteprima. Un'impronta errata produce HTTP 400 via REST. Dopo l'esecuzione verifica con `validate_policy`. Se hai sovrascritto `ignore.yaml`, ripristinalo manualmente dalla copia indicata in `backup_path`.
```yaml
# Anteprima del piano selezionato
service: alexa_surface_manager.apply_policy
data:
  execute: false
  # expected_source_hash: "<sha256_del_piano_approvato>"
```

### `validate_semantic_policy` — Valida policy semantica
- **Scopo:** controlla le regole dedicate ai dispositivi con più funzioni (`semantic_devices.yaml`). **Quando:** dopo aver modificato la policy semantica. **Pannello:** Compatibilità Alexa.
- **Classe:** LW · **Esterno:** nessuno · **Locale:** scrittura report. **Campi opzionali:** `semantic_policy_path` (default: `semantic_devices.yaml` nella cartella dati configurata dell'integrazione). Una `output_dir` diversa nella chiamata sposta solo i report; un percorso di policy esplicito sostituisce il default. **Gate reale:** nessuno · **confirm:** no · **hash:** no.
- **Output:** report validazione. **Bersaglio:** nessuno. **Verifica:** rileggi l'esito. **Recupero:** non necessario. **Irreversibile:** no.
```yaml
service: alexa_surface_manager.validate_semantic_policy
```

### `render_semantic_policy` — Anteprima file policy semantica
- **Scopo:** genera l'anteprima del file delle regole per i dispositivi composti, senza scriverlo. **Quando:** prima di applicare la policy semantica. **Pannello:** Compatibilità Alexa (anteprima).
- **Classe:** PX · **Esterno:** nessuno · **Locale:** artefatto staging. **Campi opzionali:** `report_path`. **Gate reale:** anteprima/dry-run · **confirm:** no · **hash:** no.
- **Output:** anteprima file. **Bersaglio:** nessuno. **Verifica:** leggi l'anteprima. **Recupero:** non necessario. **Irreversibile:** no.
```yaml
service: alexa_surface_manager.render_semantic_policy
```

### `apply_semantic_policy` — Applica policy semantica
- **Scopo:** applica le regole dei dispositivi composti scrivendo `semantic_devices.yaml`. **Quando:** dopo revisione. **Pannello:** Compatibilità Alexa (solo anteprima).
- **Classe:** **MUT** · **Esterno:** nessuno · **Locale:** **scrittura file protetto** (`semantic_devices.yaml`) + report.
- **Campi:** `execute` (default `false`), `confirm` (default `false`); opzionali `report_path`, `semantic_policy_path` (default: `semantic_devices.yaml` nella cartella dati configurata dell'integrazione, come per la validazione). **Gate reale:** **execute + confirm** · **confirm:** **sì** · **hash:** **NO (non accettato).**
- **Controlli.** `apply_semantic_policy` non accetta `expected_source_hash`. Dopo l'esecuzione verifica con `validate_semantic_policy`. Se hai sovrascritto `semantic_devices.yaml`, ripristinalo manualmente dalla copia indicata in `backup_path`.
```yaml
# Dopo aver rivisto il report di render_semantic_policy
service: alexa_surface_manager.apply_semantic_policy
data:
  report_path: render_semantic_policy_esempio.json
  execute: false
```

---

# Gruppo 7 — Compatibilità / bridge nativo

### `audit_complex_devices` — Audit dispositivi complessi
- **Scopo:** individua i dispositivi complessi che richiedono regole dedicate. **Quando:** con dispositivi multi-funzione. **Pannello:** Compatibilità Alexa.
- **Classe:** LW · **Esterno:** Alexa lettura · **Locale:** scrittura report. **Campi:** solo `output_dir`. **Gate reale:** nessuno · **confirm:** no · **hash:** no.
- **Output:** report. **Bersaglio:** nessuno. **Verifica:** leggi il report. **Recupero:** non necessario. **Irreversibile:** no.
```yaml
service: alexa_surface_manager.audit_complex_devices
```

### `build_semantic_device_model` — Modello dispositivi semantici
- **Scopo:** ricostruisce come sono composti i dispositivi con più funzioni. **Quando:** prima di configurare la policy semantica. **Pannello:** Compatibilità Alexa.
- **Classe:** LW · **Esterno:** Alexa lettura · **Locale:** scrittura report. **Campi opzionali:** `yaml_path` (default `alexa.yaml`), `scripts_path` (default `scripts.yaml`), `semantic_policy_path`, `package_paths`. La lista esplicita sostituisce il percorso predefinito del package comune Matter/Shelly. Includi tutti i file necessari. **Gate reale:** nessuno · **confirm:** no · **hash:** no.
- **Output:** report modello. **Bersaglio:** nessuno. **Verifica:** leggi il modello. **Recupero:** non necessario. **Irreversibile:** no.
```yaml
service: alexa_surface_manager.build_semantic_device_model
```

### `build_master_feature_wizard` — Wizard funzione principale
- **Scopo:** guida la scelta della funzione principale per i dispositivi con più funzioni. **Quando:** per decidere la funzione "master". **Pannello:** Compatibilità Alexa (anteprima).
- **Classe:** PX · **Esterno.** Nessuna richiesta ad Alexa, usa i report locali · **Locale:** artefatto staging. **Campi opzionali:** `report_path`. **Gate reale:** anteprima/dry-run · **confirm:** no · **hash:** no.
- **Output:** artefatto wizard. **Bersaglio:** nessuno. **Verifica:** apri il wizard. **Recupero:** non necessario. **Irreversibile:** no.
```yaml
service: alexa_surface_manager.build_master_feature_wizard
```

### `build_master_feature_create_plan` — Piano creazione funzione principale
- **Scopo:** prepara il piano per creare la funzione principale scelta, senza applicarlo. **Quando:** dopo il wizard. **Pannello:** Compatibilità Alexa (anteprima).
- **Classe:** PX · **Esterno:** nessuno · **Locale:** artefatto staging. **Campi opzionali (default tra parentesi):** `name` (`""`), `master_entity`, `power_entity`, `feature_entity`, `area`, `verified_matter` (`false`), `supported_features`, `display_category` (`LIGHT`), `package_path`, `yaml_path` (`alexa.yaml`), `semantic_policy_path`. **Gate reale:** anteprima/dry-run · **confirm:** no · **hash:** no.
- **Output:** piano. **Bersaglio:** nessuno. **Verifica:** leggi il piano. **Recupero:** non necessario. **Irreversibile:** no. **Nota:** **Crea una luce composta** richiede relè, lampadina e nuova luce. Seleziona `verified_matter` per una lampadina registrata con Matter. Il piano standard segnala le azioni degli script che HA non trova. Configurale prima di usare la luce. Per il bianco regolabile il modello Matter usa i limiti in kelvin dichiarati dalla lampadina. Se la coppia di valori manca o è incoerente usa i limiti predefiniti. Se le funzioni scelte sono incompatibili con le modalità dichiarate in HA, controlla l’avviso nel piano e rivedi la scelta.
```yaml
service: alexa_surface_manager.build_master_feature_create_plan
data:
  name: "Luce di esempio"
  master_entity: "<id_luce_virtuale>"
  power_entity: "<id_rele>"
  feature_entity: "<id_luce_intelligente>"
  verified_matter: false
```

### `build_native_discovery_preview` — Anteprima discovery nativa
- **Scopo:** mostra come i dispositivi verrebbero presentati ad Alexa dall'integrazione nativa. **Quando:** per valutare la compatibilità nativa. **Pannello:** Compatibilità Alexa.
- **Classe:** LW · **Esterno.** Nessuna richiesta ad Alexa, usa la configurazione locale · **Locale:** scrittura report. **Campi opzionali:** `yaml_path` (default `alexa.yaml`). **Gate reale:** anteprima (nessuna mutazione) · **confirm:** no · **hash:** no.
- **Output:** report. **Bersaglio:** nessuno (non invia nulla). **Verifica:** leggi il report. **Recupero:** non necessario. **Irreversibile:** no.
```yaml
service: alexa_surface_manager.build_native_discovery_preview
```

### `build_native_state_report_preview` — Anteprima stato nativo
- **Scopo:** mostra lo stato che l'integrazione nativa riporterebbe ad Alexa. **Quando:** verifica compatibilità. **Pannello:** Compatibilità Alexa.
- **Classe:** LW · **Esterno.** Nessuna richiesta ad Alexa, usa i report locali · **Locale:** scrittura report. **Campi opzionali:** `report_path`. **Gate reale:** anteprima · **confirm:** no · **hash:** no.
- **Output:** report. **Bersaglio:** nessuno. **Verifica:** leggi il report. **Recupero:** non necessario. **Irreversibile:** no.
```yaml
service: alexa_surface_manager.build_native_state_report_preview
```

### `build_native_readiness_report` — Report prontezza nativa
- **Scopo:** controlla se l'integrazione nativa è pronta a rispondere ad Alexa. **Quando:** prima di affidarsi al bridge nativo. **Pannello:** Compatibilità Alexa.
- **Classe:** LW · **Esterno.** Nessuna richiesta ad Alexa, usa i report locali · **Locale:** scrittura report. **Campi opzionali:** `report_path`. **Gate reale:** nessuno · **confirm:** no · **hash:** no.
- **Output:** report prontezza. **Bersaglio:** nessuno. **Verifica:** leggi il report. **Recupero:** non necessario. **Irreversibile:** no.
```yaml
service: alexa_surface_manager.build_native_readiness_report
```

### `build_native_directive_plan` — Piano direttive native
- **Scopo:** simula i comandi che Alexa invierebbe ai dispositivi, senza eseguirli. **Quando:** per capire il comportamento nativo. **Pannello:** Compatibilità Alexa.
- **Classe:** LW · **Esterno.** Nessuna richiesta ad Alexa, usa i report locali · **Locale:** scrittura report. **Campi opzionali:** `report_path`. **Gate reale:** anteprima (dry-run, nessun comando reale) · **confirm:** no · **hash:** no.
- **Output:** report simulazione. **Bersaglio:** nessuno. **Verifica:** leggi il report. **Recupero:** non necessario. **Irreversibile:** no.
```yaml
service: alexa_surface_manager.build_native_directive_plan
```

### `build_native_handler_fixtures` — Fixture handler nativi
- **Scopo:** genera i dati di prova usati per verificare la compatibilità con Alexa. **Quando:** per test/diagnostica avanzata. **Pannello:** Compatibilità Alexa/Strumenti.
- **Classe:** LW · **Esterno.** Nessuna richiesta ad Alexa, usa i report locali · **Locale:** scrittura report. **Campi opzionali:** `report_path`. **Gate reale:** nessuno · **confirm:** no · **hash:** no.
- **Output:** report fixture. **Bersaglio:** nessuno. **Verifica:** leggi il report. **Recupero:** non necessario. **Irreversibile:** no.
```yaml
service: alexa_surface_manager.build_native_handler_fixtures
```

### `build_native_dispatch_dry_run` — Prova instradamento nativo

Il campo facoltativo `state_report_path` seleziona il JSON di `build_native_state_report_preview` sotto la cartella di configurazione. Il file deve avere la struttura prevista. Un percorso errato interrompe la prova. Omettendolo, il servizio usa l'ultimo report disponibile o i segnaposto.

- **Scopo:** verifica in prova come i comandi vengono instradati ai dispositivi. **Quando:** diagnostica di instradamento. **Pannello:** Compatibilità Alexa.
- **Classe:** LW · **Esterno.** Nessuna richiesta ad Alexa, usa i report locali · **Locale:** scrittura report. **Campi opzionali:** `report_path`, `state_report_path`. **Gate reale:** anteprima (dry-run) · **confirm:** no · **hash:** no.
- **Output:** report. **Bersaglio:** nessuno. **Verifica:** leggi il report. **Recupero:** non necessario. **Irreversibile:** no.
```yaml
service: alexa_surface_manager.build_native_dispatch_dry_run
```

---

# Gruppo 8 — Report e storico

### `export_report` — Esporta report
- **Scopo:** esporta un report esistente in un formato scelto. **Quando:** per estrarre/convertire un report già generato. **Pannello:** Storico.
- **Classe:** LW · **Esterno:** nessuno · **Locale:** scrittura report. **Campi opzionali:** `report_path`, `plan_path`, `report_prefix` (default `audit_alexa_to_ha`), `format` (default `csv`; ammessi `csv`/`md`/`markdown`), `sections`. **Gate reale:** nessuno · **confirm:** no · **hash:** no.
- **Output:** file esportato. **Bersaglio:** nessuno. **Verifica:** apri il file esportato. **Recupero:** non necessario. **Irreversibile:** no.
```yaml
service: alexa_surface_manager.export_report
data:
  report_path: report_example.json
  format: csv
```

### `prune_reports` — Pulizia report
- **Scopo:** elimina i report datati mantenendo i più recenti. **Quando:** quando lo storico è troppo grande. **Pannello:** Storico (parte in prova).
- **Classe:** **MUT** · **Esterno:** nessuno · **Locale:** **cancellazione file** (+ report di esito).
- **Campi:** `execute` (default `false`), `confirm` (default `false`); opzionali `keep_latest` (default 5), `keep_days` (default 14), `prefixes`. **Default/dry-run:** senza `execute` elenca cosa verrebbe eliminato (`dry_run`, `deleted=0`). **Gate reale:** **execute + confirm** · **confirm:** **sì** · **hash:** no.
- **Output:** report con `kept`/`deleted`. **Bersaglio reale:** **file di report su disco.** **Verifica:** l'elenco report è ridotto come atteso. **Recupero:** **NESSUNO — cancellazione definitiva.** **Irreversibile:** **sì.** **Rifiuti:** `execute` senza `confirm`; `keep_latest`/`keep_days` non validi.
```yaml
# Anteprima (sicura) — mostra cosa verrebbe eliminato:
service: alexa_surface_manager.prune_reports
data:
  keep_latest: 5
  execute: false
```

---

# Gruppo 9 — Riparazioni, rollback e mutazioni dirette

### `build_repair_plan` — Piano di riparazione
- **Scopo.** Dopo l’audit rigenera i piani precedenti. Le correzioni per stanze Alexa e aree HA possono essere alternative per la stessa entità. In **Applica** rivedi l’anteprima e scegli la direzione.
- **Classe:** PX · **Esterno:** Alexa lettura · **Locale:** artefatto staging. **Campi opzionali:** `domains`, `manufacturer` (default `Home Assistant`), `include_snapshot` (default `true`). **Gate reale:** anteprima/dry-run · **confirm:** no · **hash:** no.
- **Piano dedicato.** Il campo facoltativo `physical_changes` accetta da una a dieci richieste esplicite. Il piano risultante scade dopo 15 minuti. Rivedi tutte le operazioni prima di approvarlo.
```yaml
service: alexa_surface_manager.build_repair_plan
```

### `apply_repair_plan` — Applica piano di riparazione
- **Scopo:** esegue le modifiche già esaminate e confermate. **Quando:** dopo aver rivisto il piano. **Pannello:** Applica (solo anteprima).
- **Classe:** **MUT** · **Esterno:** Alexa o Home Assistant · **Locale:** report ed eventuali modifiche alla configurazione.
- **Piani ordinari.** Scegli il report con `plan_path` o `report_path`. Sono facoltativi `sections`, `max_actions` (default 50), `allow_delete` (default `false`) ed `expected_source_hash`. Per eseguire servono `execute: true` e `confirm: true`.
- **Correzioni opposte per la stessa entità.** Seleziona `sections: [room_membership]` per modificare Alexa oppure `sections: [ha_area_suggestions]` per modificare HA. Se includi entrambe le direzioni, anche omettendo `sections`, l’anteprima salta le proposte in conflitto. L’esecuzione via REST restituisce HTTP 400 prima di scrivere, anche con `max_actions: 1`. Per gli spostamenti ASM verifica l’appartenenza alla destinazione prima di rimuovere quella iniziale.
- **Correzioni fisiche.** Indica solo `sections: [physical_changes]` anche in anteprima. Il limite `max_actions` deve coprire tutto il piano. Per eseguire, oltre a `execute` e `confirm`, **è obbligatorio** `expected_source_hash` con lo SHA-256 del piano approvato. Un'impronta errata produce HTTP 400 via REST per entrambi i tipi di piano.
- **Verifica e recupero.** Controlla con `audit_alexa_to_ha` e `list_rooms`. Usa `rollback_apply_report` per le sole operazioni reversibili. Le eliminazioni richiedono `allow_delete: true` e sono irreversibili.
```yaml
# Anteprima di un piano dedicato già generato
service: alexa_surface_manager.apply_repair_plan
data:
  plan_path: piano_esempio.json
  sections: [physical_changes]
  execute: false
```

### `build_autofix_plan` — Piano correzioni automatiche
- **Scopo:** raccoglie le correzioni sicure che possono essere applicate in blocco. **Quando:** per una pulizia guidata. **Pannello:** Applica (anteprima).
- **Classe:** PX · **Esterno:** Alexa lettura · **Locale:** artefatto staging. **Campi opzionali:** `plan_path`, `report_path`, `include_delete_groups` (default `false`). **Gate reale:** anteprima/dry-run · **confirm:** no · **hash:** no.
- **Output:** piano. **Bersaglio:** nessuno. **Verifica:** leggi il piano. **Recupero:** non necessario. **Irreversibile:** no.
```yaml
service: alexa_surface_manager.build_autofix_plan
```

### `apply_autofix_plan` — Applica correzioni automatiche
- **Scopo:** applica le correzioni automatiche approvate. **Quando:** dopo aver rivisto il piano autofix. **Pannello:** Applica (solo anteprima).
- **Classe:** **MUT** · **Esterno:** **Alexa mutazione** (rinomina/appartenenza; delete gruppi se `allow_delete_groups`) · **Locale:** scrittura report.
- **Campi:** `execute` (default `false`), `confirm` (default `false`); opzionali `plan_path`, `report_path`, `include_manual_review` (default `false`), **`allow_delete_groups` (default `false`)**, `max_actions` (default 50). **Gate reale:** **execute + confirm** · **confirm:** **sì** · **hash:** no.
- **Verifica.** Leggi il report e controlla con `list_rooms`. Per le rinomine di gruppo usa la coda del pannello. Il piano automatico le salta. `rollback_apply_report` copre le azioni reversibili. Le eliminazioni sono definitive.
```yaml
# Dopo aver rivisto il report di build_autofix_plan
service: alexa_surface_manager.apply_autofix_plan
data:
  plan_path: build_autofix_plan_esempio.json
  execute: false
```

### `rollback_apply_report` — Annulla un'applicazione

Nel pannello apri **Storico** e scegli un report eseguito di `apply_repair_plan` o `apply_ha_area_suggestions` con operazioni inverse registrate. Il pannello simula il ripristino. Non esiste un annullamento generale della coda.

- **Scopo:** annulla un'applicazione precedente ripristinando le azioni reversibili. **Quando:** dopo un apply con esito inatteso. **Pannello:** Storico — **forzato a prova a vuoto** (esecuzione live solo via chiamata diretta).
- **Classe:** **MUT** · **Esterno:** **Alexa/HA mutazione (azioni inverse)** · **Locale:** scrittura report.
- **Campi:** `execute` (default `false`); opzionali `plan_path`, `report_path`, `sections`, `max_actions` (default 50). **`confirm` NON è presente** né in schema né nell'handler. **Default/dry-run:** senza `execute` è prova. **Gate reale:** **solo `execute`** · **confirm:** **no (assente)** · **hash:** no.
- **Area di un'entità.** Passa in `report_path` il report di esecuzione di `apply_ha_area_suggestions`. Verifica nell'anteprima l'entità e l'area precedente, anche se ereditata dal dispositivo. Approva il ripristino prima di eseguire il servizio. ASM salta la riga se l'assegnazione è cambiata e verifica l'esito dopo la scrittura.
- **Limiti.** Il servizio considera solo le operazioni riuscite (`EXECUTED` con `ok: true`) con un'azione inversa supportata. Non ricrea dispositivi o gruppi eliminati.
```yaml
# Anteprima del ripristino di un'area
service: alexa_surface_manager.rollback_apply_report
data:
  report_path: apply_ha_area_suggestions_esempio.json
  sections: [ha_area_suggestions]
  execute: false
```

### `rename_endpoint` — Rinomina dispositivo Alexa
- **Scopo:** cambia il nome di un dispositivo nell'account Alexa. **Quando:** per correggere nomi ambigui. **Pannello:** Risolvi, coda (richiede digitare `EXECUTE`).
- **Classe:** **MUT** · **Esterno:** **Alexa mutazione** · **Locale:** scrittura report.
- **Campi.** Indica `new_name` e almeno uno tra `endpoint_id`, `entity_id` e `name`. Puoi aggiungere `manufacturer` ed `expected_current_name`. I campi `allow_multiple` ed `execute` sono disattivati per impostazione predefinita. Per eseguire basta `execute: true`.
- **Output:** report con `inventory_change`. **Bersaglio reale:** **nome dispositivo Alexa.** **Verifica:** `audit_alexa_to_ha`/`refresh_inventory`. **Recupero:** ripeti la rinomina indicando il nome precedente. **Irreversibile:** no. **Rifiuti:** nessun selettore; corrispondenze multiple senza `allow_multiple`.
```yaml
# Anteprima (sicura):
service: alexa_surface_manager.rename_endpoint
data:
  entity_id: light.example
  new_name: Nome Esempio
  execute: false
```

### `rename_group` — Rinomina stanza/gruppo Alexa
- **Scopo:** cambia il nome di una stanza o gruppo Alexa. **Quando:** per correggere il nome di una stanza. **Pannello:** Risolvi, coda (`EXECUTE`).
- **Classe:** **MUT** · **Esterno:** **Alexa mutazione** · **Locale:** scrittura report.
- **Campi:** **obbligatorio `new_name`**; selettore gruppo (`group_id`/`group_name`, almeno uno); `execute` (default `false`); opzionale `expected_current_name`. **Gate reale:** **solo `execute`** · **confirm:** **no** · **hash:** no.
- **Output:** report. **Bersaglio reale:** **nome gruppo Alexa.** **Verifica:** `list_rooms`. **Recupero:** ripeti la rinomina indicando il nome precedente. **Irreversibile:** no. **Rifiuti:** nessun selettore gruppo.
```yaml
# Anteprima (sicura):
service: alexa_surface_manager.rename_group
data:
  group_name: group_example
  new_name: Stanza Esempio
  execute: false
```

### `delete_endpoint` — Elimina dispositivo Alexa
- **Scopo:** elimina un dispositivo dall'account Alexa. **Quando:** solo se davvero necessario. **Pannello:** disponibile solo come servizio HA.
- **Classe:** **MUT** · **Esterno:** **Alexa mutazione** · **Locale:** scrittura report.
- **Anteprima.** Indica almeno un selettore tra `endpoint_id`, `entity_id` e `name`. Puoi aggiungere `manufacturer` come filtro. `expected_current_name` è facoltativo in anteprima. `allow_multiple`, `execute` e `confirm` sono disattivati per impostazione predefinita.
- **Esecuzione.** Servono `execute: true`, `confirm: true` e **`expected_current_name` con il nome attuale esatto** di ogni dispositivo selezionato. Nessun controllo tramite hash.
- **Output:** report. **Bersaglio reale:** **dispositivo Alexa (eliminato).** **Verifica:** `refresh_inventory`. **Recupero:** **NESSUNO da ASM.** Ricrea il dispositivo riabilitando l'integrazione/skill/dispositivo di origine, poi discovery. **Irreversibile:** **sì (da ASM).** **Rifiuti:** `execute` senza `confirm`.
```yaml
# ELIMINAZIONE IRREVERSIBILE. Esempio commentato per la sola anteprima.
# service: alexa_surface_manager.delete_endpoint
# data:
#   entity_id: light.example
#   expected_current_name: Esempio Lampada
#   execute: false   # NON impostare true senza un piano di recupero manuale
#   confirm: false
```

### `delete_group` — Elimina stanza/gruppo Alexa
- **Scopo:** elimina una stanza o gruppo dall'account Alexa. **Quando:** solo se davvero necessario. **Pannello:** solo anteprima del gruppo.
- **Classe:** **MUT** · **Esterno:** **Alexa mutazione** · **Locale:** scrittura report.
- **Campi.** Individua un solo gruppo con `group_id` o `group_name`. Il gruppo deve essere vuoto, senza membri né sottogruppi. Per eliminarlo servono `execute: true`, `confirm: true` e `expected_current_name` con il nome esatto. In anteprima il nome atteso è facoltativo.
- **Output:** report. **Bersaglio reale:** **gruppo Alexa (eliminato).** **Verifica:** `list_rooms`. **Recupero:** l’eliminazione è definitiva. Se necessario crea un nuovo gruppo nell’app Alexa e ricostruisci le assegnazioni. **Irreversibile:** **sì (da ASM).** **Rifiuti:** `execute` senza `confirm`.
```yaml
# ELIMINAZIONE IRREVERSIBILE. Esempio commentato per la sola anteprima.
# service: alexa_surface_manager.delete_group
# data:
#   group_name: group_example
#   expected_current_name: group_example
#   execute: false   # NON impostare true senza ricreazione manuale prevista
#   confirm: false
```

### `add_endpoint_to_group` — Aggiungi dispositivo a stanza
- **Scopo:** aggiunge un dispositivo a una stanza Alexa. **Quando:** per correggere l'appartenenza. **Pannello:** Risolvi, coda (`EXECUTE`).
- **Classe:** **MUT** · **Esterno:** **Alexa mutazione (appartenenza)** · **Locale:** scrittura report.
- **Campi.** Scegli il gruppo con `group_id` o `group_name` e il dispositivo con `endpoint_id`, `entity_id` o `name`. Puoi filtrare per `manufacturer`. `execute` e `allow_multiple` sono disattivati per impostazione predefinita. **Gate reale:** **solo `execute`** · **confirm:** **no** · **hash:** no.
- **Output:** report. **Bersaglio reale:** **appartenenza gruppo Alexa.** **Verifica:** `list_rooms`. **Recupero:** **azione inversa** = `remove_endpoint_from_group`. **Irreversibile:** no. **Rifiuti:** selettori mancanti.
```yaml
# Anteprima (sicura):
service: alexa_surface_manager.add_endpoint_to_group
data:
  group_name: group_example
  entity_id: light.example
  execute: false
```

### `remove_endpoint_from_group` — Togli dispositivo da stanza
- **Scopo:** toglie un dispositivo da una stanza Alexa. **Quando:** per correggere l'appartenenza. **Pannello:** Risolvi, coda (`EXECUTE`).
- **Classe:** **MUT** · **Esterno:** **Alexa mutazione (appartenenza)** · **Locale:** scrittura report.
- **Campi.** Scegli il gruppo con `group_id` o `group_name` e il dispositivo con `endpoint_id`, `entity_id` o `name`. Puoi filtrare per `manufacturer`. `execute` e `allow_multiple` sono disattivati per impostazione predefinita. **Gate reale:** **solo `execute`** · **confirm:** **no** · **hash:** no.
- **Output:** report. **Bersaglio reale:** **appartenenza gruppo Alexa.** **Verifica:** `list_rooms`. **Recupero:** **azione inversa** = `add_endpoint_to_group`. **Irreversibile:** no. **Rifiuti:** selettori mancanti.
```yaml
# Anteprima (sicura):
service: alexa_surface_manager.remove_endpoint_from_group
data:
  group_name: group_example
  entity_id: light.example
  execute: false
```

---

### `control_master_light` — Controllo verificato della luce composta

- **Scopo:** esegue i comandi di una luce virtuale Matter con alimentazione separata. È il backend dei template generati con `verified_matter: true`; non aggiunge un pulsante agli strumenti avanzati.
- **Classe:** **MUT** · **Esterno:** **HA mutazione** · **Locale:** nessun file; evento `alexa_surface_manager_master_control` con esito.
- **Campi obbligatori:** `master_entity`, `power_entity`, `feature_entity`, `operation` (`turn_on` oppure `turn_off`). ASM individua automaticamente il nodo e l'endpoint Matter.
- **Prerequisiti anche in anteprima.** Dichiara un solo abbinamento tra luce master, relè e lampadina in `semantic_devices.yaml`. Tutte e tre le entità devono essere presenti in Home Assistant e `feature_entity` deve essere una luce registrata con l'integrazione Matter. Se manca il file o la registrazione Matter, ASM indica nel messaggio cosa correggere e si ferma prima di inviare comandi.
- **Parametri per `turn_on`.** Puoi indicare `brightness` (1-255) e al massimo uno tra `color_temp_kelvin`, `hs_color` e `rgb_color`. Per `turn_off` ometti tutti e quattro i parametri.
- **Capacità della lampadina.** Le funzioni richieste devono figurare nella configurazione semantica. Quando HA indica chiaramente le modalità supportate, il controller rifiuta quelle incompatibili anche in anteprima. Rispetta l’intervallo di temperatura dichiarato in kelvin. È prevista una tolleranza per gli arrotondamenti.
- **Gate reale:** anteprima per impostazione predefinita; esecuzione solo con `execute: true` e `confirm: true`. Non accetta `output_dir`, percorsi, nodo o endpoint.
- **Accensione.** Dopo il ritorno dell’alimentazione o se la lampadina è indisponibile a relè acceso, ASM attende la risposta Matter prima di inviare il comando. Con `brightness` controlla sia lo stato sia il livello. Le richieste per la stessa coppia sono eseguite in sequenza. Se una richiesta interrompe la riconnessione, quella successiva deve completare il controllo.
- **Verifica.** ASM controlla lo stato finale del relè e le proprietà richieste alla lampadina. Se il colore RGB o HS oppure la luminosità all’avvio risultano discordanti, può effettuare una seconda lettura entro lo stesso limite di tempo. Se la discordanza persiste, segnala un errore. Nessun comando viene ripetuto automaticamente.
- **Esiti.** L’evento distingue `preview`, `on`, `off`, `superseded` (richiesta superata da una più recente), `power_only_off` e `failed`. Se la lampadina è irraggiungibile ma il relè risulta spento dopo il comando, `power_only_off` segnala con un avviso che è stato verificato solo il taglio dell’alimentazione. La verifica si basa sugli stati riferiti dai dispositivi.
- **Compatibilità:** richiede integrazione Matter attiva e API client riconoscibili. In caso di incompatibilità rifiuta l'operazione prima di comandare. Gli altri master mantengono il percorso precedente finché non vengono convertiti esplicitamente.

---

# Matrice di sicurezza delle mutazioni (17 servizi MUT)

| Servizio | Bersaglio | Anteprima | execute | confirm | EXECUTE pannello | hash | backup auto | rollback | Irreversibile |
|---|---|---|---|---|---|---|---|---|---|
| `control_master_light` | **HA** (coppia relè/lampadina dichiarata) | sì | sì | **sì** | assente | no | non applicabile | comando inverso esplicito | no |
| `start_discovery` | Alexa (Amazon) | sì | sì | **sì** | — | no | no | **no** | **sì** (Amazon) |
| `sync_rooms_from_ha_areas` | Alexa (appartenenza ADD/REMOVE) | sì | sì | **sì** | — | no | no | ripristino manuale | no |
| `apply_ha_area_suggestions` | **HA** (area entità) | sì | sì | **sì** | — | no | no | `rollback_apply_report` | no |
| `apply_alexa_yaml_plan` | file `alexa.yaml` | sì | sì | **sì** | — | **opzionale** | se esiste | manuale dal backup | no |
| `apply_policy` | file `ignore.yaml` | sì | sì | **sì** | — | **opzionale** | se esiste | manuale dal backup | no |
| `apply_semantic_policy` | file `semantic_devices.yaml` | sì | sì | **sì** | — | **no** | se esiste | manuale dal backup | no |
| `apply_repair_plan` | Alexa o HA | sì | sì | **sì** | — | vedi nota | secondo l'azione | solo azioni reversibili | eliminazioni |
| `apply_autofix_plan` | Alexa (gruppi eliminabili se `allow_delete_groups`) | sì | sì | **sì** | — | no | no | `rollback_apply_report` (reversibili) | solo eliminazioni |
| `rollback_apply_report` | Alexa/HA (azioni inverse) | sì | sì | **no** | forzato dry-run | no | no | n/a (è il ripristino) | non ricrea voci eliminate |
| `rename_endpoint` | Alexa (nome) | sì | sì | **no** | `EXECUTE` | no | no | azione inversa | no |
| `rename_group` | Alexa (nome) | sì | sì | **no** | `EXECUTE` | no | no | azione inversa | no |
| `add_endpoint_to_group` | Alexa (appartenenza) | sì | sì | **no** | `EXECUTE` | no | no | azione inversa (remove) | no |
| `remove_endpoint_from_group` | Alexa (appartenenza) | sì | sì | **no** | `EXECUTE` | no | no | azione inversa (add) | no |
| `delete_group` | Alexa (gruppo vuoto, nome attuale esatto richiesto) | sì | sì | **sì** | — | no | no | **no** | **sì (da ASM)** |
| `delete_endpoint` | Alexa (richiede il nome attuale esatto per eliminare il dispositivo) | sì | sì | **sì** | — | no | no | **no** | **sì (da ASM)** |
| `prune_reports` | file di report | sì | sì | **sì** | — | no | no | **no** | **sì** |

**Nota sull'impronta.** `expected_source_hash` è facoltativo per `apply_policy`, `apply_alexa_yaml_plan` e i piani ordinari di `apply_repair_plan`. Per le correzioni fisiche specifica `sections: [physical_changes]` anche in anteprima. L'esecuzione richiede l'impronta. Un'impronta errata produce HTTP 400 via REST.

**File protetti.** `apply_semantic_policy` non accetta l'impronta. I tre servizi che scrivono file protetti salvano una copia univoca dei byte originali prima di sovrascrivere il file. Per il ripristino manuale usa `backup_path`.

**Aree e stanze.** `rollback_apply_report` può ripristinare l'area di un'entità dal report eseguito di `apply_ha_area_suggestions`. Verifica e approva prima l'anteprima. Per eseguire usa una chiamata diretta con `execute: true`, senza `confirm`. La sincronizzazione delle stanze modifica le appartenenze Alexa e richiede un recupero manuale.

---

*Per procedure operative, casi pratici e workflow: [docs/MANUALE_UTENTE_IT.md](MANUALE_UTENTE_IT.md). Contratto e ciclo di vita: [docs/INSTALLATION_CONTRACT.md](INSTALLATION_CONTRACT.md). Migrazione storica: [MIGRATION.md](../MIGRATION.md).*
