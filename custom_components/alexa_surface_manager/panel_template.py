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
    <div id="status" class="status" role="status" aria-live="polite" hidden></div>
    <details class="section-nav">
      <summary>Vai a sezione</summary>
      <nav id="view-tabs" class="view-tabs" role="tablist" aria-label="Sezioni"></nav>
    </details>
  </header>
  <main>
    <section id="overview" class="overview" data-views="dashboard">
      <div id="overview-hero"></div>
      <details class="path-help">
        <summary>Come procedere in quattro passaggi</summary>
      <ol class="overview-path" aria-label="Percorso operativo">
        <li><b>1. Aggiorna l'analisi</b><span>Legge i dati e salva report. Non invia comandi ai dispositivi.</span></li>
        <li><b>2. Scegli un oggetto</b><span>Leggi il rilievo e la data. Le righe non sono dispositivi guasti.</span></li>
        <li><b>3. Leggi l'effetto</b><span>Una proposta mostra cosa cambierebbe e quali prerequisiti mancano.</span></li>
        <li><b>4. Rivedi e conferma</b><span>Solo per azioni disponibili, dopo un'anteprima. La conferma resta esplicita.</span></li>
      </ol>
      </details>
      <label class="guided-search-label" for="guided-search">Cerca un dispositivo o un problema</label>
      <input id="guided-search" class="guided-search" type="search" placeholder="Nome dispositivo o entità" autocomplete="off">
      <div id="overview-recs" class="guided-overview"></div>
      <details class="evidence-help">
        <summary>Controlli eseguiti ed esiti da verificare</summary>
        <section id="functional-evidence" class="functional-evidence"></section>
      </details>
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
      <button data-open-expert>Apri il catalogo degli strumenti</button>
      <div id="landing-status" class="landing-strip"></div>
      <details class="tutorial" id="guided-mode">
        <summary>Come funziona · Modalità guidata</summary>
        <p class="tutorial-intro">Segui il percorso sicuro: prima guardi, poi provi, poi confermi. Niente si modifica finché non esegui l'ultimo passo con conferma.</p>
        <ol class="guided-steps">
          <li><span class="risk-badge risk-ro">sola lettura</span> <b>1. Controlla stato</b> — vedi cosa non va. <a data-view="dashboard" class="step-link">Apri stato</a></li>
          <li><span class="risk-badge risk-dry">anteprima</span> <b>2. Scegli una proposta</b> — controlla destinatario ed effetto. Usa Anteprima sulla riga. <button data-open-proposals class="step-link">Scegli proposta</button></li>
          <li><span class="risk-badge risk-ro">sola lettura</span> <b>3. Rivedi il risultato</b> — controlla l’esito di ogni proposta prima di procedere. <button data-open-results class="step-link">Apri esiti</button></li>
          <li><span class="risk-badge risk-dry">anteprima</span> <b>4. Esposizione e regole</b> — qui puoi preparare i piani. Per modificare i file usa i servizi dedicati in Home Assistant.</li>
          <li><span class="risk-badge risk-del">applica</span> <b>5. Conferma in coda</b> — solo per rinomine e appartenenze alle stanze. Dopo l’anteprima digita <code>EXECUTE</code> e conferma. <button data-open-queue class="step-link">Vai alla coda</button></li>
          <li><span class="risk-badge risk-ro">sola lettura</span> <b>6. Verifica il risultato</b> — rileggi nomi e stanze dopo la modifica. <button data-service="refresh_inventory" class="step-link">Aggiorna inventario</button></li>
        </ol>
        <div class="tutorial-warn">
          <p>La coda permette di rinominare dispositivi o gruppi e di aggiungere o togliere dispositivi dalle stanze.</p>
          <p>Per i file confronta l’impronta del piano con quella approvata. Se differiscono, genera una nuova anteprima.</p>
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
      <div class="toolbar device-tools">
        <button id="open-device-editor" class="primary" type="button" aria-expanded="false" aria-controls="device-editor">Gestisci un dispositivo Alexa</button>
        <button id="open-group-rename" type="button">Rinomina un gruppo Alexa</button>
      </div>
      <div id="device-editor" class="action-panel" role="region" aria-labelledby="device-title" hidden>
        <div class="toolbar">
          <h2 id="device-title">Dispositivi Alexa</h2>
          <button type="button" id="device-refresh">Aggiorna elenco</button>
        </div>
        <p class="muted">Modifica il nome o le stanze su Alexa. Gli ID, le aree e le automazioni di Home Assistant restano invariati.</p>
        <form id="device-form">
          <div class="device-fields device-filter">
            <label>Cerca dispositivo<input id="device-search" type="search" autocomplete="off" placeholder="Nome, stanza, produttore o entità HA"></label>
            <label class="device-toggle"><input type="checkbox" id="device-duplicates">Solo nomi duplicati <span id="device-duplicate-count"></span></label>
          </div>
          <div class="toolbar device-pages">
            <span class="muted" id="device-count" role="status" aria-live="polite"></span>
            <div class="toolbar" id="device-pager" hidden>
              <button id="device-prev" type="button">Precedenti</button>
              <button id="device-next" type="button">Successivi</button>
            </div>
          </div>
          <div class="device-fields">
            <label>Dispositivo Alexa<select id="device-endpoint" aria-describedby="device-duplicate-info" required></select></label>
          </div>
          <p id="device-duplicate-info" hidden></p>
          <div id="device-current" hidden></div>
          <div class="device-fields" id="device-options" hidden>
            <label>Operazione<select id="device-operation" required>
              <option value="rename">Rinomina su Alexa</option>
              <option value="add">Aggiungi a una stanza</option>
              <option value="move">Sposta in un’altra stanza</option>
              <option value="remove">Rimuovi da una stanza</option>
            </select></label>
            <label>Nuovo nome<input id="device-name" type="text" autocomplete="off" required></label>
            <label hidden><span id="device-room-label">Cerca stanza</span><input id="device-room-search" type="search" autocomplete="off" placeholder="Filtra le stanze" disabled></label>
            <label hidden>Stanza di partenza<select id="device-source" required disabled></select></label>
            <label hidden>Stanza di destinazione<select id="device-destination" required disabled></select></label>
          </div>
          <p id="device-hint" class="muted" role="status" aria-live="polite"></p>
          <button id="device-submit" class="primary" type="submit" disabled>Prepara la modifica</button>
          <button id="device-queue" type="button" hidden>Rivedi la coda</button>
        </form>
      </div>
      <details class="review-guide">
      <summary>Applica modifiche in sicurezza</summary>
      <p class="guide-intro">Non serve fidarsi al buio: prima vedi cosa cambierebbe, poi confermi in modo esplicito.</p>
      <div class="guide-steps">
        <div class="guide-step"><span class="risk-badge risk-dry">anteprima</span><div class="gnum">1 · Anteprima</div><p>Scegli una riga e controlla su quale dispositivo o stanza interviene. Premi Anteprima sulla riga scelta.</p><button data-open-proposals>Scegli proposta</button></div>
        <div class="guide-step"><div class="gnum">2 · Rivedi</div><p>Verifica il risultato. Una prova bloccata o parziale richiede un controllo dei dettagli.</p><button data-open-results>Apri esiti</button></div>
        <div class="guide-step"><div class="gnum">3 · File di configurazione</div><p>Per esposizione e regole il pannello si ferma al piano e all’anteprima. Applica il piano da Home Assistant con il servizio documentato.</p><details class="tech-details"><summary>Verifica</summary><p class="file">Usa <code>apply_alexa_yaml_plan</code> o <code>apply_policy</code>. Passa il valore di <code class="hash-block" id="guide-hash">recommended_expected_source_hash</code> come <code>expected_source_hash</code> al servizio.</p></details></div>
        <div class="guide-step guide-exec"><span class="risk-badge risk-del">applica</span><div class="gnum">4 · Conferma in coda</div><p>Solo per rinomine e appartenenze alle stanze. Dopo l’anteprima leggi i destinatari, digita <code>EXECUTE</code> e conferma.</p><button class="danger" data-open-queue>Vai alla coda</button></div>
        <div class="guide-step"><span class="risk-badge risk-ro">sola lettura</span><div class="gnum">5 · Verifica</div><p>Rileggi l’inventario e confronta nomi e appartenenze dopo la modifica.</p><button data-service="refresh_inventory">Aggiorna inventario</button></div>
      </div>
      </details>
    </section>
    <section id="voice-ready-overview" class="voice-overview" data-views="all"></section>
    <section id="dashboard-focus" class="dashboard-focus" data-views="all"></section>
    <section id="metrics" class="metrics" data-views="all"></section>
    <section id="group-rename" class="action-panel" data-views="rooms" aria-labelledby="group-rename-title">
      <h2 id="group-rename-title">Rinomina un gruppo Alexa</h2>
      <p class="muted">Cambia il nome usato nei comandi vocali. I dispositivi nel gruppo e le aree di Home Assistant restano invariati.</p>
      <form id="group-rename-form">
        <label hidden>Cerca gruppo<input type="search" id="group-rename-search" autocomplete="off" placeholder="Filtra i gruppi"></label>
        <label>Gruppo Alexa<select id="group-rename-source" required></select></label>
        <label>Nuovo nome<input id="group-rename-name" type="text" autocomplete="off" required></label>
        <button id="group-rename-submit" class="primary" type="submit">Prepara la rinomina</button>
        <button id="group-rename-refresh" type="button">Aggiorna gruppi</button>
      </form>
      <p id="group-rename-hint" class="muted" role="status" aria-live="polite"></p>
    </section>
    <section id="resolve-groups" class="resolve-groups" data-views="actions rooms yaml native"></section>
    <section id="workbench" class="workbench" data-views="all"></section>
    <section id="advanced-tools" class="advanced-tools" data-views="tools all">
      <h2>Strumenti avanzati</h2>
    <details class="quick-actions">
      <summary>Azioni rapide</summary>
      <div class="quickbar">
        <button class="primary" data-service="audit_alexa_to_ha" data-preset="all">Analizza dispositivi e stanze</button>
        <button data-service="refresh_inventory">Elenco dispositivi</button>
        <button id="reload">Ricarica</button>
      </div>
    </details>
      <p class="advanced-tools-intro">Funzioni tecniche, diagnostica e operazioni manuali. Le modifiche richiedono sempre una conferma esplicita.</p>
      <div class="tool-controls" id="command-menu">
        <input type="search" id="tool-search" placeholder="Cerca servizio o funzione" aria-label="Cerca servizio o funzione">
        <details class="catalog-filters">
          <summary>Filtra per categoria o tipo di operazione</summary>
        <div id="tool-category-filters" class="filters" aria-label="Filtra per categoria"></div>
        <div id="tool-risk-filters" class="filters" aria-label="Filtra per tipo di operazione"></div>
        </details>
        <span id="tool-count" class="muted"></span>
      </div>
      <div id="tool-cards" class="tool-groups"></div>
    </section>
    <details class="action-panel" id="discovery-form" data-views="tools all">
      <summary>Ricerca Alexa (AASKA)</summary>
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
    </details>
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
        <p id="group-rename-review" role="status" hidden></p>
        <div id="device-result" hidden>
          <p id="device-review" role="status" aria-live="polite"></p>
          <button id="device-return" type="button">Torna ai dispositivi</button>
        </div>
        <div class="toolbar">
          <button id="queue-select-visible">Seleziona visibili</button>
          <button id="queue-clear">Svuota coda</button>
          <button id="queue-build-approved-yaml-plan">Approva piano esposizione</button>
          <button id="queue-build-approved-policy-plan">Approva regole</button>
          <button id="queue-dry-run" class="primary">Anteprima coda</button>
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
        <p id="last-plan-result" role="status">Usa Anteprima su una proposta per leggere qui il risultato. Sotto trovi i report delle applicazioni disponibili.</p>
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
      <p id="export-artifact" class="file"></p>
      <div class="history-diff-panel">
        <h3>Simula un ripristino</h3>
        <p>Puoi simulare le operazioni recuperabili dei report di correzione o assegnazione aree. Questa prova non annulla la coda.</p>
        <label class="field">Report di origine
          <select id="rollback-report"></select>
        </label>
        <button id="rollback-preview" disabled>Simula il ripristino</button>
        <div id="rollback-status" class="status" role="status"></div>
      </div>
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
