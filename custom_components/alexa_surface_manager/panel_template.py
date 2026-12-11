"""AlexaSurfaceManager panel HTML template.

CSS/JS in panel_css.py / panel_js.py (M1 split). Served output byte-identical:
PANEL_HTML reassembled by concatenation, no interpolation.
"""

from .panel_css import PANEL_CSS
from .panel_js import PANEL_JS

_HEAD = """<!doctype html>
<html lang="it">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Alexa Surface Manager</title>
  <style>
"""
_MID = """  </style>
</head>
<body>
  <header>
    <h1>Alexa Surface Manager</h1>
    <nav id="mode-bar" class="mode-bar" role="tablist" aria-label="Modalità"></nav>
    <div id="attention-banner" class="attention-banner" role="status" aria-live="polite"></div>
    <details class="quick-actions">
      <summary>Azioni rapide</summary>
      <div class="quickbar">
        <button class="primary" data-service="audit_alexa_to_ha" data-preset="all">Analizza dispositivi e stanze</button>
        <button data-service="refresh_inventory">Elenco dispositivi</button>
        <button id="reload">Ricarica</button>
      </div>
    </details>
    <details class="command-menu" id="command-menu">
      <summary>Modalità esperto — servizi avanzati</summary>
      <div class="command-groups">
        <div class="command-group">
          <p class="command-group-title">Audit</p>
          <div class="toolbar">
            <button data-service="audit_alexa_to_ha" data-preset="ha">Audit HA</button>
            <button data-service="check_alexa_session">Session check</button>
            <button data-service="list_rooms">Stanze</button>
            <button data-service="build_room_membership_editor">Membership</button>
            <button data-service="build_room_assignment_editor">Room assignment</button>
            <button data-service="diff_inventory">Diff</button>
            <button data-service="build_post_discovery_drift">Post-discovery</button>
            <button data-service="validate_policy">Policy check</button>
            <button data-service="build_policy_editor">Policy editor</button>
            <button data-service="render_policy">Policy YAML</button>
            <button data-service="build_approved_policy_plan">Approved policy</button>
            <button data-service="apply_policy">Policy apply dry-run</button>
            <button data-service="run_voice_ready_check">Run voice check</button>
            <button data-service="build_attention_report">Next actions</button>
            <button data-service="build_voice_ready_report">Voice ready</button>
          </div>
        </div>
        <div class="command-group">
          <p class="command-group-title">Policy</p>
          <div class="toolbar">
            <button data-service="audit_complex_devices">Policy device</button>
            <button data-service="validate_semantic_policy">Semantic policy</button>
            <button data-service="render_semantic_policy">Semantic policy YAML</button>
            <button data-service="apply_semantic_policy">Semantic policy dry-run</button>
            <button data-service="build_semantic_device_model">Semantic model</button>
            <button data-service="build_master_feature_wizard">Master wizard</button>
            <button data-service="build_master_feature_create_plan">Create master</button>
            <button data-service="build_native_discovery_preview">Native preview</button>
            <button data-service="build_native_state_report_preview">Native state</button>
            <button data-service="build_native_readiness_report">Native readiness</button>
            <button data-service="build_native_directive_plan">Native directives</button>
            <button data-service="build_native_handler_fixtures">Native fixtures</button>
            <button data-service="build_native_dispatch_dry_run">Native dispatch</button>
            <button data-service="build_voice_surface_report">Voice surface</button>
            <button data-service="build_voice_command_report">Voice commands</button>
            <button data-service="build_homeless_triage">Homeless triage</button>
            <button data-service="build_rename_advisor">Rename advisor</button>
          </div>
        </div>
        <div class="command-group">
          <p class="command-group-title">YAML</p>
          <div class="toolbar">
            <button data-service="audit_alexa_yaml">Audit YAML</button>
            <button data-service="build_yaml_editor">YAML editor</button>
            <button data-service="build_alexa_yaml_plan">YAML plan</button>
            <button data-service="build_yaml_cleanup_plan">YAML cleanup plan</button>
            <button data-service="build_semantic_yaml_plan">Semantic YAML plan</button>
            <button data-service="render_alexa_yaml">YAML preview</button>
            <button data-service="apply_alexa_yaml_plan">YAML apply dry-run</button>
          </div>
        </div>
        <div class="command-group">
          <p class="command-group-title">Piani</p>
          <div class="toolbar">
            <button data-service="build_room_sync_plan">Room sync plan</button>
            <button data-service="build_room_sync_plan" data-preset="external">External cleanup</button>
            <button data-service="build_repair_plan">Repair plan</button>
            <button data-service="build_autofix_plan">Autofix plan</button>
            <button data-service="apply_repair_plan">Repair dry-run</button>
            <button data-service="apply_autofix_plan">Autofix dry-run</button>
          </div>
        </div>
        <div class="command-group">
          <p class="command-group-title">Stanze</p>
          <div class="toolbar">
            <button data-service="sync_rooms_from_ha_areas">Sync HA->Alexa</button>
            <button data-service="suggest_ha_areas_from_alexa">Alexa->HA hints</button>
            <button data-service="apply_ha_area_suggestions">Apply Alexa->HA dry-run</button>
          </div>
        </div>
        <div class="command-group">
          <p class="command-group-title">Operazioni</p>
          <div class="toolbar">
            <button data-service="start_discovery">Prepara una ricerca Alexa</button>
            <button data-service="prune_reports">Prune report dry-run</button>
            <button data-service="rollback_apply_report">Rollback dry-run</button>
            <button data-service="export_report" data-format="csv">Export CSV</button>
            <button data-service="export_report" data-format="markdown">Export MD</button>
          </div>
        </div>
      </div>
    </details>
    <div id="status" class="status"></div>
    <details class="section-nav">
      <summary>Vai a sezione</summary>
      <nav id="view-tabs" class="view-tabs" role="tablist" aria-label="Alexa Surface Manager views"></nav>
    </details>
  </header>
  <main>
    <section id="overview" class="overview" data-views="dashboard">
      <div id="overview-hero"></div>
      <ol class="overview-path" aria-label="Percorso operativo">
        <li><b>1. Aggiorna l'analisi</b><span>Legge i dati e salva report. Non invia comandi ai dispositivi.</span></li>
        <li><b>2. Scegli un oggetto</b><span>Leggi il rilievo e la data. Le righe non sono dispositivi guasti.</span></li>
        <li><b>3. Leggi l'effetto</b><span>Una proposta mostra cosa cambierebbe e quali prerequisiti mancano.</span></li>
        <li><b>4. Rivedi e conferma</b><span>Solo per azioni disponibili, dopo un'anteprima. La conferma resta esplicita.</span></li>
      </ol>
      <label class="guided-search-label" for="guided-search">Cerca un dispositivo o un problema</label>
      <input id="guided-search" class="guided-search" type="search" placeholder="Nome dispositivo o entità" autocomplete="off">
      <div id="overview-recs" class="guided-overview"></div>
      <section id="functional-evidence" class="functional-evidence"></section>
      <details class="overview-count-details">
        <summary>Come leggere i conteggi dei report</summary>
        <p>Criticità e avvisi contano rilievi, anche ripetuti per lo stesso oggetto. Le proposte automatiche sono suggerimenti da rivedere, non azioni autorizzate. I numeri nelle sezioni contano righe di report. Non sommare questi valori per stimare dispositivi guasti.</p>
        <div id="overview-metrics" class="overview-metrics"></div>
      </details>
      <details class="overview-help">
        <summary>Come funziona e cosa può modificare</summary>
        <ul class="overview-help-list">
          <li><b>Analisi</b>: legge i dati e crea report, senza modificare nulla.</li>
          <li><b>Anteprima</b>: prepara le modifiche e mostra cosa cambierebbe, senza applicarle.</li>
          <li><b>Modifica</b>: applica i cambiamenti ad Alexa o alla configurazione di Home Assistant, sempre dopo una conferma esplicita.</li>
          <li><b>Strumenti tecnici</b>: i comandi avanzati e i report completi sono in «Strumenti avanzati».</li>
        </ul>
      </details>
    </section>
    <section id="task-landing" class="task-landing" data-views="all">
      <div id="landing-status" class="landing-strip"></div>
      <details class="tutorial" id="guided-mode">
        <summary>Come funziona · Modalità guidata</summary>
        <p class="tutorial-intro">Segui il percorso sicuro: prima guardi, poi provi, poi confermi. Niente si modifica finché non esegui l'ultimo passo con conferma.</p>
        <ol class="guided-steps">
          <li><span class="risk-badge risk-ro">sola lettura</span> <b>1. Controlla stato</b> — vedi cosa non va. <a data-view="dashboard" class="step-link">Apri stato</a></li>
          <li><span class="risk-badge risk-dry">anteprima</span> <b>2. Genera proposta (anteprima)</b> — crea un report di anteprima senza applicare modifiche. <button data-service="apply_policy" class="step-link">Genera anteprima</button></li>
          <li><span class="risk-badge risk-ro">sola lettura</span> <b>3. Rivedi report</b> — controlla cosa cambierebbe. <a data-view="actions" class="step-link">Apri report</a></li>
          <li><span class="risk-badge risk-ro">sola lettura</span> <b>4. Copia/verifica hash</b> — copia <code class="hash-block">recommended_expected_source_hash</code> del report approvato.</li>
          <li><span class="risk-badge risk-del">applica</span> <b>5. Esegui con conferma</b> — solo qui si scrive: incolla l'hash, digita EXECUTE, conferma. <a data-open-queue class="step-link">Vai alla coda</a></li>
          <li><span class="risk-badge risk-ro">sola lettura</span> <b>6. Verifica risultato</b> — ricontrolla stato e sessione. <button data-service="check_alexa_session" class="step-link">Verifica</button></li>
        </ol>
        <div class="tutorial-warn">
          <p>⚠ Le modifiche reali richiedono <b>execute + confirm</b>.</p>
          <p>⚠ Non applicare un report se l'hash non corrisponde.</p>
          <p>⚠ Le API Alexa sono private/non ufficiali: genera sempre un'<b>anteprima</b> prima. I comandi tecnici sono in <b>Strumenti avanzati</b>.</p>
        </div>
      </details>
      <div class="task-cards">
        <div class="task-card"><span class="risk-badge risk-ro">sola lettura</span><h3>Vedi stato / cosa non va</h3><p>Panoramica salute: dispositivi senza stanza, doppioni, comandi non pronti.</p><button data-view="dashboard">Apri panoramica</button></div>
        <div class="task-card"><span class="risk-badge risk-dry">anteprima</span><h3>Sistema stanze e gruppi</h3><p>Assegna i dispositivi alle stanze giuste e allinea i gruppi Alexa alle aree HA.</p><button data-view="rooms">Apri stanze</button></div>
        <div class="task-card"><span class="risk-badge risk-dry">anteprima</span><h3>Pulisci configurazione voce</h3><p>Trova voci YAML orfane o entità mancanti e prepara una pulizia sicura.</p><button data-view="yaml">Apri voce/YAML</button></div>
        <div class="task-card"><span class="risk-badge risk-ro">sola lettura</span><h3>Verifica comandi vocali</h3><p>Analizza nomi, esposizione e compatibilità. Non verifica accensioni, colori o movimenti reali.</p><button data-service="run_voice_ready_check">Esegui verifica</button></div>
      </div>
    </section>
    <section id="safe-apply-guide" class="safe-apply-guide" data-views="actions">
      <h2>Applica modifiche in sicurezza</h2>
      <p class="guide-intro">Non serve fidarsi al buio: prima vedi cosa cambierebbe, poi confermi in modo esplicito.</p>
      <div class="guide-steps">
        <div class="guide-step"><span class="risk-badge risk-dry">anteprima</span><div class="gnum">1 · Anteprima</div><p>Genera un report di anteprima senza applicare modifiche alla configurazione.</p><button data-service="apply_policy">Genera anteprima</button></div>
        <div class="guide-step"><div class="gnum">2 · Rivedi</div><p>Apri il report in "Modalità esperto" e controlla cosa cambierebbe.</p><button data-open-expert>Apri report</button></div>
        <div class="guide-step"><div class="gnum">3 · Copia hash</div><p>Copia il codice di verifica dal report approvato.<br><span class="muted-note">Non disponibile finché non esegui un'anteprima.</span></p><details class="tech-details"><summary>Dettagli tecnici</summary><p class="file">Campo del report: <code class="hash-block" id="guide-hash">recommended_expected_source_hash</code></p></details></div>
        <div class="guide-step guide-exec"><span class="risk-badge risk-del">applica</span><div class="gnum">4 · Applica + conferma</div><p>Nella coda esperto: incolla l'hash, digita EXECUTE e conferma.</p><button class="danger" data-open-queue>Vai alla coda</button></div>
        <div class="guide-step"><span class="risk-badge risk-ro">sola lettura</span><div class="gnum">5 · Verifica</div><p>Controlla la sessione, poi rileggi inventario e appartenenze per verificare l’effetto della modifica.</p><button data-service="check_alexa_session">Controlla sessione</button></div>
      </div>
    </section>
    <section id="voice-ready-overview" class="voice-overview" data-views="all"></section>
    <section id="dashboard-focus" class="dashboard-focus" data-views="all"></section>
    <section id="metrics" class="metrics" data-views="all"></section>
    <section id="resolve-groups" class="resolve-groups" data-views="actions rooms yaml native"></section>
    <section id="workbench" class="workbench" data-views="all"></section>
    <section id="advanced-tools" class="advanced-tools" data-views="tools all">
      <h2>Strumenti avanzati</h2>
      <p class="advanced-tools-intro">Funzioni tecniche, diagnostica e operazioni manuali. Le modifiche richiedono sempre una conferma esplicita.</p>
      <div class="tool-controls">
        <input type="search" id="tool-search" placeholder="Cerca servizio o funzione" aria-label="Cerca servizio o funzione">
        <div id="tool-category-filters" class="filters" aria-label="Filtra per categoria"></div>
        <div id="tool-risk-filters" class="filters" aria-label="Filtra per tipo di operazione"></div>
        <span id="tool-count" class="muted"></span>
      </div>
      <div id="tool-cards" class="tool-groups"></div>
    </section>
    <section class="action-panel" data-views="tools all">
      <h2>Ricerca Alexa (AASKA)</h2>
      <div class="form-grid">
        <label class="field">
          Skill ID
          <input id="discovery-skill-id" type="text" inputmode="text" autocomplete="off" spellcheck="false" placeholder="amzn1.ask.skill...">
        </label>
        <label class="field">
          Stage
          <select id="discovery-skill-stage">
            <option value="LIVE" selected>LIVE</option>
            <option value="DEVELOPMENT">DEVELOPMENT</option>
          </select>
        </label>
        <label class="field">
          PAMS partner ID
          <input id="discovery-pams-partner-id" type="text" inputmode="text" autocomplete="off" spellcheck="false">
        </label>
        <button id="discovery-dry-run">Esegui una prova</button>
      </div>
    </section>
    <details id="detail-room-audit" class="report-detail" data-views="rooms all">
      <summary><span class="report-detail-title">Verifica stanze Alexa</span><span id="detail-room-audit-count" class="detail-count"></span></summary>
      <div class="report-detail-body">
        <div class="filters" id="filters"></div>
        <details class="tech-details"><summary>Dettagli tecnici</summary><p class="file" id="audit-file"></p></details>
        <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Sezione</th>
              <th>Stato</th>
              <th>Stanza</th>
              <th>Nome</th>
              <th>Entità</th>
              <th>Origine</th>
              <th>Motivo</th>
              <th>Azione</th>
            </tr>
          </thead>
          <tbody id="rows"></tbody>
        </table>
        </div>
      </div>
    </details>
    <details id="detail-insights" class="report-detail" data-views="inventory native yaml all">
      <summary><span class="report-detail-title">Inventario e policy</span><span id="detail-insights-count" class="detail-count"></span></summary>
      <div class="report-detail-body">
        <section id="insight-summary" class="metrics"></section>
        <div class="filters" id="insight-filters"></div>
        <details class="tech-details"><summary>Dettagli tecnici</summary><p class="file" id="insight-file"></p></details>
        <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Area</th>
              <th>Stato</th>
              <th>Nome</th>
              <th>Entità</th>
              <th>Origine</th>
              <th>Dettaglio</th>
            </tr>
          </thead>
          <tbody id="insight-rows"></tbody>
        </table>
        </div>
      </div>
    </details>
    <details id="detail-room-sync" class="report-detail" data-views="rooms all">
      <summary><span class="report-detail-title">Allinea stanze</span><span id="detail-room-sync-count" class="detail-count"></span></summary>
      <div class="report-detail-body">
        <section id="sync-summary" class="metrics"></section>
        <div class="filters" id="sync-filters"></div>
        <details class="tech-details"><summary>Dettagli tecnici</summary><p class="file" id="sync-file"></p></details>
        <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Direzione</th>
              <th>Stato</th>
              <th>Nome</th>
              <th>Entità</th>
              <th>Area/room</th>
              <th>Alexa attuale</th>
              <th>Dettaglio</th>
            </tr>
          </thead>
          <tbody id="sync-rows"></tbody>
        </table>
        </div>
      </div>
    </details>
    <details id="detail-plans" class="report-detail" data-views="actions yaml rooms all">
      <summary><span class="report-detail-title">Piani operativi</span><span id="detail-plans-count" class="detail-count"></span><span class="detail-open-hint">Apri piano</span></summary>
      <div class="report-detail-body">
        <p class="guide-intro">Prima verrà mostrata un'anteprima. Nessuna modifica sarà applicata finché non confermi esplicitamente.</p>
        <section id="plan-summary" class="metrics"></section>
        <div class="filters" id="plan-filters"></div>
        <div class="queue-panel">
        <div class="toolbar">
          <button id="queue-select-visible">Seleziona visibili</button>
          <button id="queue-clear">Svuota coda</button>
          <button id="queue-build-approved-yaml-plan">Approva piano esposizione</button>
          <button id="queue-build-approved-policy-plan">Approva regole</button>
          <span class="badge-mode badge-dryrun">anteprima</span>
          <button id="queue-dry-run">Anteprima coda</button>
        </div>
        <details class="execute-controls" id="execute-controls">
          <summary>Apri i controlli di modifica</summary>
          <div class="toolbar">
            <input id="queue-confirm" type="text" placeholder="EXECUTE" aria-label="Scrivi EXECUTE per confermare la coda">
            <span class="badge-mode badge-execute">applica</span>
            <button class="danger" id="queue-execute">Applica le modifiche in coda</button>
          </div>
        </details>
        <div id="queue-status" class="status"></div>
        <div id="queue-approval-wizard" class="approval-wizard hidden"></div>
        <div id="queue-approval-details" class="approval-detail-wrap hidden"></div>
        <details class="tech-details">
          <summary>Dettagli tecnici</summary>
          <p class="file" id="plan-file"></p>
          <textarea id="queue-preview" readonly></textarea>
        </details>
      </div>
        <dialog id="queue-execute-dialog" class="execute-dialog">
        <h2>Conferma l'applicazione delle modifiche</h2>
        <p id="queue-execute-summary" class="muted"></p>
        <ul id="queue-execute-list"></ul>
        <div class="toolbar">
          <button id="queue-execute-cancel" value="cancel">Annulla</button>
          <button class="danger" id="queue-execute-confirm" value="confirm">Applica le modifiche</button>
        </div>
        </dialog>
        <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Coda</th>
              <th>Piano</th>
              <th>Operazione</th>
              <th>Oggetto</th>
              <th>Rischio</th>
              <th>Stato</th>
              <th>Motivo</th>
              <th>Azione</th>
            </tr>
          </thead>
          <tbody id="plan-rows"></tbody>
        </table>
        </div>
      </div>
    </details>
    <details id="detail-apply" class="report-detail" data-views="actions all">
      <summary><span class="report-detail-title">Applica / ripristina</span><span id="detail-apply-count" class="detail-count"></span></summary>
      <div class="report-detail-body">
        <section id="apply-summary" class="metrics"></section>
        <details class="tech-details">
          <summary>Dettagli tecnici</summary>
          <p class="file" id="apply-file"></p>
          <div id="apply-source-hash" class="hashline"></div>
        </details>
        <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Report</th>
              <th>Stato</th>
              <th>Operazione</th>
              <th>Oggetto</th>
              <th>Motivo</th>
              <th>Esito</th>
              <th>Azione</th>
            </tr>
          </thead>
          <tbody id="apply-rows"></tbody>
        </table>
        </div>
      </div>
    </details>
    <section data-views="history all">
      <h2>Storico report</h2>
      <section id="history-summary" class="metrics"></section>
      <div class="history-diff-panel">
        <p class="muted">Confronta due versioni dell'elenco dispositivi per vedere cosa è cambiato.</p>
        <div class="history-diff-grid">
          <label class="field">
            Versione precedente
            <select id="history-diff-before"></select>
          </label>
          <label class="field">
            Versione successiva
            <select id="history-diff-after"></select>
          </label>
          <button id="history-diff-selected">Confronta le versioni</button>
        </div>
        <div id="history-diff-status" class="status"></div>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Report</th>
              <th>Generato</th>
              <th>Riepilogo</th>
              <th>Azione</th>
            </tr>
          </thead>
          <tbody id="history-rows"></tbody>
        </table>
      </div>
    </section>
  </main>
  <script>
"""
_TAIL = """  </script>
</body>
</html>
"""

PANEL_HTML = _HEAD + PANEL_CSS + _MID + PANEL_JS + _TAIL
