"""AlexaSurfaceManager panel styles."""

PANEL_CSS = """    :root {
      color-scheme: light dark;
      --bg: #101010;
      --panel: #1b1b1b;
      --panel-2: #242424;
      --line: #3a3a3a;
      --text: #f1f1f1;
      --muted: #a8a8a8;
      --accent: #16c7b7;
      --warn: #f0b429;
      --bad: #ff6b6b;
      --ok: #7bd88f;
    }
    /* Light theme: system preference + explicit HA data-theme override. */
    @media (prefers-color-scheme: light) {
      :root {
        --bg: #f5f6f7;
        --panel: #ffffff;
        --panel-2: #eceef0;
        --line: #d3d7dc;
        --text: #16191d;
        --muted: #5c636b;
        --accent: #0f766e;
        --warn: #a15c00;
        --bad: #b42318;
        --ok: #1a7f37;
      }
    }
    :root[data-theme="light"] {
      --bg: #f5f6f7; --panel: #ffffff; --panel-2: #eceef0; --line: #d3d7dc;
      --text: #16191d; --muted: #5c636b; --accent: #0f766e;
      --warn: #a15c00; --bad: #b42318; --ok: #1a7f37;
    }
    :root[data-theme="dark"] {
      --bg: #101010; --panel: #1b1b1b; --panel-2: #242424; --line: #3a3a3a;
      --text: #f1f1f1; --muted: #a8a8a8; --accent: #16c7b7;
      --warn: #f0b429; --bad: #ff6b6b; --ok: #7bd88f;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      background: var(--bg);
      color: var(--text);
      font: 14px/1.45 system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    }
    header {
      position: static;
      background: var(--bg);
      border-bottom: 1px solid var(--line);
      padding: 14px 18px;
    }
    h1 { margin: 0 0 10px; font-size: 22px; font-weight: 650; letter-spacing: 0; }
    h2 { margin: 22px 0 10px; font-size: 16px; font-weight: 650; letter-spacing: 0; }
    button, select {
      border: 1px solid var(--line);
      background: var(--panel-2);
      color: var(--text);
      border-radius: 6px;
      padding: 7px 10px;
      font: inherit;
    }
    button { cursor: pointer; }
    button:hover { border-color: var(--accent); }
    button.primary { background: #0f766e; border-color: #0f766e; color: #fff; }
    button.danger { border-color: var(--bad); color: var(--bad); }
    button.danger:hover { background: var(--bad); color: #fff; border-color: var(--bad); }
    a:focus-visible, button:focus-visible, select:focus-visible, input:focus-visible,
    [tabindex]:focus-visible {
      outline: 2px solid var(--accent);
      outline-offset: 2px;
    }
    .badge-mode {
      display: inline-block; padding: 1px 8px; border-radius: 999px;
      font-size: 11px; font-weight: 650; border: 1px solid var(--line);
    }
    .badge-dryrun { color: var(--muted); }
    .badge-execute { color: var(--bad); border-color: var(--bad); }
    .hashline {
      margin: 6px 0 0; padding: 4px 8px; border: 1px solid var(--line);
      border-radius: 6px; background: var(--panel-2);
      font: 12px/1.4 ui-monospace, SFMono-Regular, Menlo, monospace;
      color: var(--muted); word-break: break-all; user-select: all;
    }
    .hashline:empty { display: none; }
    .attention-banner { display: none; }
    .attention-banner.warn, .attention-banner.bad {
      display: block; margin: 8px 0 0; padding: 8px 12px; border-radius: 6px;
      font-size: 13px; font-weight: 600; border: 1px solid var(--line);
      background: var(--panel-2);
    }
    .attention-banner.warn { color: var(--warn); border-color: var(--warn); }
    .attention-banner.bad { color: var(--bad); border-color: var(--bad); }
    .task-landing { margin: 0 0 18px; }
    .landing-strip { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 12px; }
    .lchip { border: 1px solid var(--line); background: var(--panel-2); border-radius: 999px; padding: 5px 12px; font-size: 12px; }
    .lchip.ok { border-color: var(--ok); color: var(--ok); }
    .lchip.warn { border-color: var(--warn); color: var(--warn); }
    .lchip.bad { border-color: var(--bad); color: var(--bad); }
    .task-cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 14px; }
    .task-card { border: 1px solid var(--line); background: var(--panel); border-radius: 12px; padding: 16px; display: flex; flex-direction: column; gap: 10px; }
    .task-card h3 { margin: 0; font-size: 16px; }
    .task-card p { margin: 0; color: var(--muted); font-size: 13px; flex: 1; }
    .task-card button { align-self: flex-start; }
    .risk-badge { align-self: flex-start; font-size: 11px; font-weight: 700; letter-spacing: .03em; padding: 3px 9px; border-radius: 6px; text-transform: uppercase; }
    .risk-ro { background: #14322e; color: var(--ok); }
    .risk-dry { background: #2b2a12; color: var(--warn); }
    .risk-mut { background: #3a2410; color: #ffb27a; }
    .risk-del { background: #3a1414; color: var(--bad); }
    .safe-apply-guide { border: 1px solid var(--line); background: var(--panel); border-radius: 12px; padding: 16px; margin: 0 0 18px; }
    .safe-apply-guide h2 { margin: 0 0 4px; font-size: 16px; }
    .guide-intro { margin: 0 0 12px; color: var(--muted); font-size: 13px; }
    .guide-steps { display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 10px; }
    .guide-step { border: 1px solid var(--line); background: var(--panel-2); border-radius: 8px; padding: 10px; display: flex; flex-direction: column; gap: 6px; }
    .guide-step p { margin: 0; color: var(--muted); font-size: 12px; flex: 1; }
    .guide-step .gnum { color: var(--accent); font-weight: 700; font-size: 13px; }
    .guide-step.guide-exec { border-color: #7f1d1d; }
    .guide-step button { align-self: flex-start; }
    .hash-block { font-family: ui-monospace, monospace; background: #0b0d11; border: 1px solid var(--line); border-radius: 6px; padding: 1px 6px; font-size: 11px; user-select: all; word-break: break-all; }
    .muted-note { color: var(--muted); font-size: 11px; }
    .quick-actions, .section-nav { margin: 4px 0; }
    .quick-actions > summary, .section-nav > summary { cursor: pointer; color: var(--muted); font-size: 13px; padding: 6px 0; }
    .quick-actions > .quickbar { margin-top: 6px; }
    .section-nav > .view-tabs { margin-top: 6px; }
    main { padding: 18px; }
    .toolbar, .filters { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
    .quickbar {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      align-items: center;
      margin-bottom: 8px;
    }
    .mode-bar {
      display: flex;
      gap: 8px;
      flex-wrap: wrap;
      margin: 4px 0 10px;
    }
    .mode-bar button {
      min-height: 38px;
      padding: 0 16px;
      font-weight: 600;
    }
    .view-tabs {
      display: flex;
      gap: 6px;
      overflow-x: auto;
      padding: 2px 0 8px;
      scrollbar-width: thin;
    }
    .view-tabs button {
      display: inline-flex;
      align-items: center;
      gap: 7px;
      white-space: nowrap;
      min-height: 34px;
    }
    .tab-count {
      display: inline-grid;
      place-items: center;
      min-width: 22px;
      height: 20px;
      padding: 0 6px;
      border-radius: 999px;
      background: #121212;
      color: var(--muted);
      font-size: 12px;
      font-weight: 700;
    }
    button.primary .tab-count {
      background: rgba(255, 255, 255, 0.16);
      color: var(--text);
    }
    .metrics {
      display: grid;
      grid-template-columns: repeat(5, minmax(0, 1fr));
      gap: 10px;
      margin: 16px 0;
    }
    .metric {
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 10px 12px;
      min-height: 72px;
    }
    .metric .label { color: var(--muted); font-size: 12px; }
    .metric .value { margin-top: 4px; font-size: 26px; font-weight: 700; letter-spacing: 0; }
    .metric.ok .value { color: var(--ok); }
    .metric.warn .value { color: var(--warn); }
    .metric.bad .value { color: var(--bad); }
    .dashboard-focus {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
      gap: 12px;
      margin: 0 0 16px;
    }
    .workflow-card {
      display: grid;
      gap: 12px;
      align-content: space-between;
      min-height: 150px;
      border: 1px solid var(--line);
      border-radius: 8px;
      background: var(--panel);
      padding: 13px;
    }
    .workflow-card-head {
      display: flex;
      justify-content: space-between;
      gap: 12px;
      align-items: flex-start;
    }
    .workflow-card-title {
      margin: 0;
      font-size: 15px;
      font-weight: 700;
      letter-spacing: 0;
    }
    .workflow-card-state {
      font-size: 12px;
      font-weight: 750;
      letter-spacing: 0;
      text-transform: uppercase;
      white-space: nowrap;
    }
    .workflow-card.ok .workflow-card-state { color: var(--ok); }
    .workflow-card.warn .workflow-card-state { color: var(--warn); }
    .workflow-card.bad .workflow-card-state { color: var(--bad); }
    .workflow-card-value {
      font-size: 26px;
      line-height: 1;
      font-weight: 800;
      letter-spacing: 0;
    }
    .workflow-card.ok .workflow-card-value { color: var(--ok); }
    .workflow-card.warn .workflow-card-value { color: var(--warn); }
    .workflow-card.bad .workflow-card-value { color: var(--bad); }
    .workflow-card-detail {
      color: var(--muted);
      min-height: 38px;
      overflow-wrap: anywhere;
    }
    .workflow-card-actions {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 8px;
    }
    .workflow-card-actions button {
      width: 100%;
      min-width: 0;
      white-space: normal;
    }
    .workbench {
      display: grid;
      grid-template-columns: minmax(220px, 0.34fr) minmax(0, 1fr);
      gap: 14px;
      margin-bottom: 18px;
    }
    .workbench-master {
      border-right: 1px solid var(--line);
      padding-right: 14px;
    }
    .workbench-title {
      margin: 0;
      font-size: 18px;
      font-weight: 700;
      letter-spacing: 0;
    }
    .workbench-copy {
      margin: 6px 0 12px;
      color: var(--muted);
    }
    .workbench-count {
      display: flex;
      align-items: baseline;
      gap: 7px;
      margin-bottom: 12px;
    }
    .workbench-count strong {
      color: var(--warn);
      font-size: 30px;
      line-height: 1;
    }
    .priority-list {
      display: grid;
      gap: 8px;
    }
    .priority-item {
      border: 1px solid var(--line);
      border-radius: 8px;
      background: var(--panel);
    }
    .priority-item[open] { border-color: #5b5b5b; }
    .priority-item > summary {
      display: grid;
      grid-template-columns: auto minmax(0, 1fr) auto;
      gap: 9px;
      align-items: center;
      cursor: pointer;
      list-style: none;
      padding: 10px 11px;
    }
    .priority-item > summary::-webkit-details-marker { display: none; }
    .priority-rank {
      color: var(--muted);
      font-size: 12px;
      font-weight: 750;
    }
    .priority-heading { min-width: 0; }
    .priority-title {
      display: block;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
      font-weight: 700;
    }
    .priority-meta {
      display: block;
      overflow: hidden;
      color: var(--muted);
      font-size: 12px;
      text-overflow: ellipsis;
      white-space: nowrap;
    }
    .priority-body {
      display: grid;
      gap: 8px;
      border-top: 1px solid var(--line);
      padding: 10px 11px;
    }
    .priority-detail { color: var(--muted); overflow-wrap: anywhere; }
    .priority-entity { overflow-wrap: anywhere; }
    .priority-body button { justify-self: start; }
    .workbench-empty {
      border: 1px dashed var(--line);
      border-radius: 8px;
      color: var(--muted);
      padding: 18px;
      text-align: center;
    }
    .report-detail {
      border: 1px solid var(--line);
      border-radius: 8px;
      background: var(--panel);
      margin-top: 12px;
    }
    .report-detail > summary {
      display: flex;
      justify-content: space-between;
      gap: 12px;
      align-items: center;
      cursor: pointer;
      list-style: none;
      padding: 12px 14px;
      font-weight: 700;
    }
    .report-detail > summary::-webkit-details-marker { display: none; }
    .report-detail > summary::before {
      content: "+";
      color: var(--accent);
      width: 16px;
    }
    .report-detail[open] > summary::before { content: "-"; }
    .report-detail-title { flex: 1; }
    .detail-count {
      color: var(--muted);
      font-size: 12px;
      font-weight: 650;
    }
    .report-detail-body {
      border-top: 1px solid var(--line);
      padding: 0 12px 12px;
    }
    .report-detail-body > h2 { margin-top: 14px; }
    .voice-overview {
      border: 1px solid var(--line);
      border-radius: 8px;
      background: var(--panel);
      padding: 12px;
      margin-bottom: 16px;
    }
    .voice-overview.dashboard-mode {
      display: grid;
      grid-template-columns: minmax(260px, 0.9fr) minmax(320px, 1.4fr);
      gap: 12px;
      align-items: stretch;
    }
    .voice-overview-head {
      display: flex;
      justify-content: space-between;
      gap: 12px;
      align-items: flex-start;
      margin-bottom: 12px;
    }
    .voice-overview.dashboard-mode .voice-overview-head {
      margin: 0;
      padding-right: 12px;
      border-right: 1px solid var(--line);
    }
    .voice-title {
      margin: 0;
      font-size: 18px;
      font-weight: 700;
      letter-spacing: 0;
    }
    .voice-file {
      color: var(--muted);
      font-size: 12px;
      word-break: break-all;
      margin-top: 3px;
    }
    .voice-state {
      font-size: 24px;
      font-weight: 750;
      letter-spacing: 0;
      text-align: right;
      white-space: nowrap;
    }
    .voice-actions {
      display: grid;
      gap: 8px;
      justify-items: end;
    }
    .voice-state.ok { color: var(--ok); }
    .voice-state.warn { color: var(--warn); }
    .voice-state.bad { color: var(--bad); }
    .voice-overview-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
      gap: 8px;
      margin-bottom: 10px;
    }
    .voice-overview.dashboard-mode .voice-overview-grid {
      margin: 0;
      grid-template-columns: repeat(3, minmax(92px, 1fr));
    }
    .voice-stat {
      border: 1px solid var(--line);
      border-radius: 6px;
      padding: 8px 9px;
      background: #151515;
      min-height: 58px;
    }
    .voice-stat .label { color: var(--muted); font-size: 12px; }
    .voice-stat .value { margin-top: 2px; font-size: 22px; font-weight: 700; }
    .voice-stat.ok .value { color: var(--ok); }
    .voice-stat.warn .value { color: var(--warn); }
    .voice-stat.bad .value { color: var(--bad); }
    .voice-focus {
      display: grid;
      gap: 6px;
      margin-top: 10px;
    }
    .voice-focus-row {
      display: grid;
      grid-template-columns: minmax(170px, max-content) minmax(0, 1fr) 64px;
      gap: 8px;
      align-items: center;
      border-top: 1px solid var(--line);
      padding-top: 7px;
    }
    .voice-focus-row .tag { white-space: nowrap; }
    .voice-focus-row .detail {
      color: var(--muted);
      min-width: 0;
      overflow-wrap: anywhere;
    }
    .voice-focus-row .count {
      text-align: right;
      font-weight: 650;
    }
    .voice-next {
      display: grid;
      gap: 7px;
      margin-top: 12px;
      border-top: 1px solid var(--line);
      padding-top: 10px;
    }
    .voice-overview.dashboard-mode .voice-next {
      grid-column: 1 / -1;
      margin-top: 0;
    }
    .voice-next-title {
      color: var(--muted);
      font-size: 12px;
      font-weight: 650;
    }
    .voice-next-actions {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
      gap: 8px;
    }
    .voice-next-actions button {
      width: 100%;
      min-height: 36px;
      white-space: normal;
      text-align: left;
      overflow-wrap: anywhere;
    }
    .status { min-height: 24px; color: var(--muted); margin-top: 8px; }
    .status.bad { color: var(--bad); }
    .status.ok { color: var(--ok); }
    .status.warn { color: var(--warn); }
    .table-wrap { overflow: auto; border: 1px solid var(--line); border-radius: 8px; background: var(--panel); }
    table { width: 100%; border-collapse: collapse; min-width: 980px; }
    th, td { border-bottom: 1px solid var(--line); padding: 8px 9px; text-align: left; vertical-align: top; }
    th { position: sticky; top: 0; background: #181818; color: var(--muted); font-size: 12px; font-weight: 650; }
    tr:last-child td { border-bottom: 0; }
    code { color: #b7f7ef; word-break: break-word; }
    .tag { display: inline-block; border: 1px solid var(--line); border-radius: 999px; padding: 2px 7px; color: var(--muted); }
    .tag.ok { color: var(--ok); border-color: #275b35; }
    .tag.warn { color: var(--warn); border-color: #6b4e16; }
    .tag.bad { color: var(--bad); border-color: #6b2525; }
    .muted { color: var(--muted); }
    .file { color: var(--muted); margin: 8px 0 0; word-break: break-all; }
    input[type="text"], textarea {
      border: 1px solid var(--line);
      background: var(--panel-2);
      color: var(--text);
      border-radius: 6px;
      padding: 7px 10px;
      font: inherit;
    }
    textarea {
      width: 100%;
      min-height: 120px;
      margin-top: 10px;
      font-family: ui-monospace, SFMono-Regular, Consolas, "Liberation Mono", monospace;
      font-size: 12px;
    }
    .queue-panel {
      border: 1px solid var(--line);
      border-radius: 8px;
      background: var(--panel);
      padding: 12px;
      margin: 12px 0;
    }
    .queue-panel input[type="text"] { width: 180px; }
    #group-rename { scroll-margin-top: 80px; }
    #group-rename h2, #group-rename-review { margin: 0 0 8px; font-size: 16px; }
    #group-rename-review { overflow-wrap: anywhere; white-space: pre-line; font-weight: 600; }
    #group-rename-form { display: flex; flex-wrap: wrap; align-items: end; gap: 12px; }
    #group-rename-form label { display: grid; gap: 6px; flex: 1 1 220px; min-width: 0; }
    #group-rename-form input, #group-rename-form select { min-width: 0; width: 100%; min-height: 40px; box-sizing: border-box; }
    #group-rename-hint { margin-bottom: 0; }
    .device-tools { margin-bottom: 10px; }
    #device-editor, #device-review { scroll-margin-top: 85px; overflow-wrap: anywhere; }
    #device-editor { padding: clamp(12px, 2vw, 22px); }
    #device-editor .toolbar { justify-content: space-between; }
    .device-fields { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 240px), 1fr)); gap: 12px; }
    .device-fields label { display: grid; gap: 6px; min-width: 0; font-weight: 600; }
    .device-fields input, .device-fields select { width: 100%; min-width: 0; min-height: 42px; font-weight: 400; }
    #device-current, #device-review { padding: 12px; background: var(--panel-2); border-inline-start: 3px solid var(--accent); border-radius: 6px; margin: 14px 0; white-space: pre-line; }
    #device-review { font-weight: 600; }
    #device-review.bad { border-color: var(--bad); }
    #device-review.verified { border-color: var(--ok); }
    #device-result { margin-bottom: 12px; }
    #device-hint { white-space: pre-line; }
    .device-filter { align-items: end; grid-template-columns: minmax(0, 1fr) auto; }
    .device-filter .device-toggle { display: flex; align-items: center; gap: 8px; min-height: 42px; cursor: pointer; }
    .device-toggle input { width: 18px; min-height: 18px; margin: 0; accent-color: var(--accent); }
    #device-duplicate-count { border-radius: 12px; background: var(--panel-2); padding: 2px 9px; }
    .device-pages { margin: 10px 0; }
    #device-duplicate-info { color: var(--warn); margin: 8px 0; }
    @media (max-width: 620px) {
      .device-filter { grid-template-columns: minmax(0, 1fr); gap: 4px; }
      .device-pages { margin-top: 0; }
    }
    @media (max-width: 540px) {
      #group-rename-form label, #group-rename-form button { flex-basis: 100%; }
    }
    .execute-dialog {
      border: 1px solid var(--line);
      border-radius: 8px;
      background: var(--panel);
      color: var(--text);
      width: min(680px, calc(100vw - 28px));
      padding: 16px;
    }
    .execute-dialog::backdrop { background: rgba(0, 0, 0, 0.72); }
    .execute-dialog h2 { margin-top: 0; }
    .execute-dialog ul {
      max-height: 240px;
      overflow: auto;
      padding-left: 18px;
      border: 1px solid var(--line);
      border-radius: 6px;
      background: #121212;
    }
    .execute-dialog li { margin: 7px 0; }
    .execute-dialog .toolbar { justify-content: flex-end; margin-top: 12px; }
    .approval-wizard {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
      gap: 8px;
      margin-top: 10px;
    }
    .approval-wizard.hidden { display: none; }
    .approval-item {
      border: 1px solid var(--line);
      border-radius: 6px;
      background: #151515;
      padding: 8px;
      min-height: 58px;
    }
    .approval-item .label {
      color: var(--muted);
      font-size: 12px;
    }
    .approval-item .value {
      font-size: 18px;
      font-weight: 650;
      margin-top: 2px;
      word-break: break-word;
    }
    .approval-item.ok .value { color: var(--ok); }
    .approval-item.warn .value { color: var(--warn); }
    .approval-item.bad .value { color: var(--bad); }
    .approval-detail-wrap {
      margin-top: 10px;
      max-height: 220px;
      overflow: auto;
      border: 1px solid var(--line);
      border-radius: 8px;
    }
    .approval-detail-wrap.hidden { display: none; }
    .approval-detail-table {
      min-width: 760px;
      font-size: 12px;
    }
    .approval-detail-table th { top: 0; }
    .action-panel {
      border: 1px solid var(--line);
      border-radius: 8px;
      background: var(--panel);
      padding: 12px;
      margin: 12px 0;
    }
    .history-diff-panel {
      border: 1px solid var(--line);
      border-radius: 8px;
      background: var(--panel);
      padding: 12px;
      margin: 12px 0;
    }
    .form-grid {
      display: grid;
      grid-template-columns: minmax(280px, 2fr) minmax(120px, 0.7fr) minmax(220px, 1.2fr) auto;
      gap: 10px;
      align-items: end;
    }
    .field {
      display: flex;
      flex-direction: column;
      gap: 5px;
      color: var(--muted);
      font-size: 12px;
      font-weight: 650;
    }
    .field input,
    .field select {
      width: 100%;
      box-sizing: border-box;
    }
    .history-diff-grid {
      display: grid;
      grid-template-columns: minmax(220px, 1fr) minmax(220px, 1fr) auto;
      gap: 10px;
      align-items: end;
    }
    .checkbox-cell { text-align: center; }
    .checkbox-cell input { width: 18px; height: 18px; }
    section + section { margin-top: 24px; }
    .view-hidden { display: none !important; }
    @media (max-width: 900px) {
      .table-wrap {
        overflow: visible;
        border: 0;
        background: transparent;
      }
      .table-wrap table {
        min-width: 0;
      }
      .table-wrap thead {
        display: none;
      }
      .table-wrap tbody {
        display: grid;
        gap: 8px;
      }
      .table-wrap tr {
        display: block;
        border: 1px solid var(--line);
        border-radius: 8px;
        background: var(--panel);
        padding: 6px 0;
      }
      .table-wrap td {
        display: grid;
        grid-template-columns: minmax(96px, 0.36fr) minmax(0, 1fr);
        gap: 8px;
        border-bottom: 0;
        padding: 6px 10px;
        align-items: start;
      }
      .table-wrap td::before {
        content: attr(data-label);
        color: var(--muted);
        font-size: 11px;
        font-weight: 700;
      }
      .table-wrap td:empty {
        display: none;
      }
      .table-wrap .checkbox-cell {
        text-align: left;
      }
      .table-wrap button {
        width: fit-content;
        max-width: 100%;
      }
    }
    @media (max-width: 720px) {
      header, main { padding-left: 10px; padding-right: 10px; }
      h1 { font-size: 20px; }
      button, select { padding: 8px; }
      .form-grid { grid-template-columns: 1fr; }
      header { padding-top: 10px; padding-bottom: 10px; }
      h1 { margin-bottom: 8px; }
      .history-diff-grid { grid-template-columns: 1fr; }
      .quickbar {
        display: grid;
        grid-template-columns: repeat(3, minmax(0, 1fr));
        gap: 6px;
      }
      .view-tabs {
        margin-left: -2px;
        margin-right: -2px;
        padding-bottom: 7px;
      }
      .view-tabs button {
        padding: 7px 9px;
      }
      .quickbar button {
        min-width: 0;
        white-space: normal;
      }
      .dashboard-focus {
        grid-template-columns: 1fr;
        gap: 8px;
      }
      .workbench { grid-template-columns: 1fr; gap: 10px; }
      .workbench-master {
        border-right: 0;
        border-bottom: 1px solid var(--line);
        padding: 0 0 10px;
      }
      .workbench-copy { margin-bottom: 8px; }
      .workbench-count { margin-bottom: 0; }
      .priority-item > summary { grid-template-columns: auto minmax(0, 1fr); }
      .priority-item > summary .tag { grid-column: 2; width: fit-content; }
      .report-detail > summary { padding: 11px 10px; }
      .report-detail-body { padding: 0 8px 8px; }
      .workflow-card {
        min-height: 0;
        padding: 10px;
      }
      .workflow-card-actions {
        grid-template-columns: 1fr;
      }
      .voice-overview-head {
        display: grid;
        grid-template-columns: 1fr;
      }
      .voice-overview.dashboard-mode {
        display: block;
      }
      .voice-overview.dashboard-mode .voice-overview-head {
        display: grid;
        grid-template-columns: minmax(0, 1fr) auto;
        gap: 8px;
        align-items: start;
        border-right: 0;
        border-bottom: 0;
        padding-right: 0;
        padding-bottom: 0;
        margin-bottom: 8px;
      }
      .voice-overview.dashboard-mode .voice-overview-grid {
        grid-template-columns: repeat(3, minmax(0, 1fr));
        gap: 6px;
      }
      .voice-overview.dashboard-mode .voice-title {
        font-size: 16px;
      }
      .voice-overview.dashboard-mode .voice-file {
        font-size: 11px;
      }
      .voice-overview.dashboard-mode .voice-stat {
        min-height: 46px;
        padding: 6px 7px;
      }
      .voice-overview.dashboard-mode .voice-stat .label {
        font-size: 11px;
      }
      .voice-overview.dashboard-mode .voice-stat .value {
        font-size: 18px;
      }
      .voice-overview.dashboard-mode .voice-next {
        margin-top: 8px;
        padding-top: 8px;
      }
      .voice-overview.dashboard-mode .voice-next-actions {
        display: flex;
        overflow-x: auto;
        gap: 6px;
      }
      .voice-overview.dashboard-mode .voice-next-actions button {
        flex: 0 0 150px;
        min-height: 34px;
        padding: 7px 8px;
      }
      .voice-actions { justify-items: end; gap: 5px; }
      .voice-actions button { padding: 6px 8px; }
      .voice-state { text-align: right; font-size: 19px; }
      .voice-focus-row {
        grid-template-columns: 1fr;
        align-items: start;
      }
      .voice-focus-row .count { text-align: left; }
      .voice-next-actions { grid-template-columns: 1fr; }
      .status {
        min-height: 18px;
        margin-top: 6px;
        font-size: 12px;
      }
    }
    .tutorial { border: 1px solid var(--line); background: var(--panel); border-radius: 12px; padding: 4px 16px; margin: 0 0 16px; }
    .tutorial > summary { cursor: pointer; padding: 12px 0; font-weight: 650; }
    .tutorial-intro { color: var(--muted); margin: 4px 0 10px; }
    .guided-steps { margin: 0 0 10px; padding-left: 20px; display: grid; gap: 6px; }
    .guided-steps li { line-height: 1.5; }
    .step-link { border: 1px solid var(--line); background: var(--panel-2); color: var(--text); border-radius: 6px; padding: 2px 8px; font: inherit; font-size: 12px; cursor: pointer; }
    .step-link:hover { border-color: var(--accent); }
    .tutorial-warn { border-top: 1px solid var(--line); padding-top: 8px; margin-bottom: 8px; }
    .tutorial-warn p { margin: 3px 0; color: var(--warn); font-size: 13px; }
    /* N6-C1 simplified overview */
    .overview { display: flex; flex-direction: column; gap: 10px; max-width: 1000px; }
    .overview-hero { border: 1px solid var(--line); border-left: 4px solid var(--muted); background: var(--panel); border-radius: 12px; padding: 18px 20px; }
    .overview-hero.ok { border-left-color: var(--ok); }
    .overview-hero.attenzione { border-left-color: var(--warn); }
    .overview-hero.critico { border-left-color: var(--bad); }
    .overview-hero.stale { border-left-color: var(--muted); }
    .overview-badge { display: inline-block; font-size: 12px; font-weight: 800; letter-spacing: .05em; padding: 3px 10px; border-radius: 999px; margin-bottom: 8px; }
    .overview-badge.ok { background: #14322e; color: var(--ok); }
    .overview-badge.attenzione { background: #2b2a12; color: var(--warn); }
    .overview-badge.critico { background: #3a1414; color: var(--bad); }
    .overview-badge.stale { background: var(--panel-2); color: var(--muted); }
    .overview-title { margin: 4px 0 6px; font-size: 22px; }
    .overview-sentence { margin: 0 0 10px; color: var(--text); font-size: 15px; line-height: 1.45; }
    .overview-meta { color: var(--muted); font-size: 12px; margin-bottom: 14px; }
    .overview-hero-actions { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
    .link-button { border: none; background: none; color: var(--accent); font: inherit; font-size: 14px; cursor: pointer; padding: 6px 2px; }
    .link-button:hover { text-decoration: underline; }
    .overview-recs { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 12px; }
    .overview-rec { display: flex; flex-direction: column; gap: 8px; border: 1px solid var(--line); background: var(--panel); border-radius: 12px; padding: 14px 16px; }
    .overview-rec-title { margin: 0; font-size: 16px; }
    .overview-rec-explain { margin: 0; color: var(--muted); font-size: 13px; line-height: 1.4; flex: 1; }
    .overview-rec button.primary { align-self: flex-start; }
    .overview-more { justify-self: start; }
    .overview-metrics { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 10px; }
    .overview-metric { border: 1px solid var(--line); background: var(--panel-2); border-radius: 10px; padding: 10px 12px; }
    .overview-metric .label { color: var(--muted); font-size: 12px; }
    .overview-metric .value { font-size: 24px; font-weight: 700; margin-top: 2px; }
    .overview-metric.warn .value { color: var(--warn); }
    .overview-metric.bad .value { color: var(--bad); }
    .overview-help { border: 1px solid var(--line); border-radius: 10px; padding: 6px 14px; }
    .overview-help summary { cursor: pointer; font-weight: 600; padding: 6px 0; }
    .overview-help-list { margin: 6px 0 10px; padding-left: 18px; color: var(--text); font-size: 13px; line-height: 1.55; }
    @media (max-width: 720px) {
      .overview-recs { grid-template-columns: 1fr; }
      .overview-metrics { grid-template-columns: repeat(2, 1fr); }
    }
    .resolve-groups { display: grid; gap: 14px; margin-bottom: 18px; }
    .resolve-intro { margin: 0; color: var(--muted); font-size: 13px; }
    .resolve-group { border: 1px solid var(--line); background: var(--panel); border-radius: 12px; padding: 14px 16px; min-width: 0; }
    .resolve-group h2 { margin: 0; font-size: 17px; }
    .resolve-copy { margin: 4px 0 8px; font-size: 13px; }
    .resolve-count { color: var(--muted); font-size: 12px; margin-bottom: 10px; }
    .resolve-empty { color: var(--muted); font-size: 13px; border: 1px dashed var(--line); border-radius: 8px; padding: 10px 12px; }
    .resolve-row { border: 1px solid var(--line); background: var(--panel-2); border-radius: 10px; padding: 10px 12px; margin-bottom: 8px; min-width: 0; }
    .resolve-row-head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
    .resolve-row-title { margin: 0; font-size: 14px; font-weight: 650; overflow-wrap: anywhere; }
    .resolve-row-object { margin-top: 2px; font-size: 13px; font-weight: 600; color: var(--accent); overflow-wrap: anywhere; }
    .resolve-row-desc { margin: 4px 0 0; color: var(--muted); font-size: 13px; line-height: 1.4; overflow-wrap: anywhere; }
    .resolve-row-action { margin: 4px 0 0; font-size: 13px; }
    .resolve-row-controls { margin-top: 8px; }
    .resolve-toggle { margin-top: 4px; }
    .tech-details { margin-top: 8px; font-size: 12px; color: var(--muted); min-width: 0; }
    .tech-details > summary { cursor: pointer; font-size: 12px; color: var(--muted); }
    .tech-details-list { display: grid; grid-template-columns: minmax(90px, max-content) minmax(0, 1fr); gap: 2px 10px; margin: 6px 0 2px; font-size: 12px; }
    .tech-details-list dt { color: var(--muted); }
    .tech-details-list dd { margin: 0; min-width: 0; }
    .tech-details-list code { font-size: 11px; overflow-wrap: anywhere; word-break: break-all; }
    .tech-row.hidden { display: none; }
    .tech-row > td { background: var(--panel-2); }
    .tech-toggle { margin-left: 6px; font-size: 11px; }
    .plan-group-heading td { background: var(--panel-2); font-weight: 650; font-size: 13px; }
    .plan-group-toggle td { text-align: left; }
    .detail-open-hint { margin-left: auto; color: var(--accent); font-size: 12px; font-weight: 600; }
    .execute-controls { border: 1px solid var(--line); border-radius: 8px; padding: 6px 10px; margin-top: 8px; }
    .execute-controls > summary { cursor: pointer; font-size: 13px; color: var(--muted); }
    @media (max-width: 720px) {
      .resolve-row-head { align-items: flex-start; }
      .tech-details-list { grid-template-columns: 1fr; }
    }
    .metrics.metrics-stacked { display: block; }
    .metrics-grid {
      display: grid;
      grid-template-columns: repeat(5, minmax(0, 1fr));
      gap: 10px;
    }
    .metrics-tech { margin-top: 10px; }
    .metrics-tech > summary { cursor: pointer; font-size: 13px; color: var(--muted); }
    .metrics-tech .metrics-grid { margin-top: 10px; }
    .advanced-tools { margin: 16px 0; }
    .advanced-tools-intro { color: var(--muted); margin: 4px 0 12px; }
    .tool-controls { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-bottom: 14px; }
    .tool-controls input[type="search"] {
      flex: 1 1 260px;
      min-width: 200px;
      max-width: 420px;
      background: var(--panel);
      color: var(--text);
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 8px 10px;
      font-size: 14px;
    }
    #tool-count { flex-basis: 100%; font-size: 12px; }
    .tool-groups { display: flex; flex-direction: column; gap: 10px; }
    .tool-group {
      border: 1px solid var(--line);
      border-radius: 10px;
      background: var(--panel);
      padding: 8px 12px;
    }
    .tool-group > summary {
      cursor: pointer;
      display: flex;
      align-items: baseline;
      gap: 10px;
      flex-wrap: wrap;
    }
    .tool-group-title { font-weight: 650; font-size: 15px; }
    .tool-group-count { color: var(--muted); font-size: 12px; }
    .tool-group-desc { margin: 6px 0 0; font-size: 13px; }
    .tool-group-mut { border-color: var(--bad); }
    .tool-group-mut .tool-group-title::before { content: "⚠ "; }
    .tool-cards {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(270px, 1fr));
      gap: 10px;
      margin-top: 10px;
    }
    .tool-card {
      display: flex;
      flex-direction: column;
      gap: 6px;
      border: 1px solid var(--line);
      border-radius: 10px;
      background: var(--panel-2);
      padding: 10px 12px;
      min-width: 0;
    }
    .tool-card-mut { border-color: var(--bad); }
    .tool-card-head { display: flex; justify-content: space-between; gap: 8px; align-items: flex-start; }
    .tool-card-title { font-weight: 650; font-size: 14px; min-width: 0; }
    .tool-card-head .risk-badge { flex-shrink: 0; }
    .tool-card-desc { margin: 0; font-size: 13px; color: var(--muted); }
    .tool-card-meta { margin-top: auto; font-size: 13px; color: var(--muted); }
    .tool-card-meta summary { cursor: pointer; }
    .tool-card-meta[open] summary { margin-bottom: 6px; }
    .tool-card-meta code { font-size: 11px; color: var(--muted); overflow-wrap: anywhere; word-break: break-all; }
    .tool-card-foot { display: flex; }
    .tool-availability { margin: 0; font-size: 12px; font-style: italic; }
    @media (min-width: 1900px) {
      .tool-cards { grid-template-columns: repeat(5, minmax(0, 1fr)); }
    }
    @media (max-width: 1100px) {
      .metrics, .metrics-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); }
    }
    @media (max-width: 720px) {
      .metrics, .metrics-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .tool-controls input[type="search"] { max-width: none; }
    }
    @media (max-width: 460px) {
      .metrics, .metrics-grid { grid-template-columns: 1fr; }
    }

    [hidden] { display: none !important; }
    .overview { max-width: 1180px; margin: 0 auto; }
    .overview-path { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; padding: 0; margin: 18px 0 28px; list-style: none; }
    .overview-path li { border-top: 2px solid var(--line); padding: 12px 0; }
    .overview-path b, .overview-path span { display: block; }
    .overview-path span { color: var(--muted); margin-top: 5px; font-size: 13px; }
    .guided-worklist { display: grid; grid-template-columns: minmax(230px, 1fr) minmax(0, 2fr); gap: 18px; align-items: start; }
    .guided-object-list { display: grid; gap: 8px; }
    .guided-object { text-align: left; padding: 12px; background: var(--panel); }
    .guided-object strong, .guided-object span { display: block; overflow-wrap: anywhere; }
    .guided-object span { color: var(--muted); margin-top: 4px; font-size: 13px; }
    .guided-object[aria-pressed="true"] { border: 2px solid var(--accent); padding: 11px; }
    .guided-object-detail { padding: 20px; background: var(--panel); border: 1px solid var(--line); border-radius: 10px; overflow-wrap: anywhere; }
    .guided-object-detail h3 { margin-top: 0; }
    .guided-proposal { border-top: 1px solid var(--line); padding-top: 10px; margin-top: 15px; }
    .guided-proposal h4 { margin: 8px 0; }
    .guided-proposal button { display: block; margin: 12px 0 6px; max-width: 100%; white-space: normal; }
    button:disabled { opacity: .55; cursor: default; }
    .functional-evidence { margin: 30px 0 20px; }
    .functional-evidence-list { border: 1px solid var(--line); border-radius: 10px; overflow: hidden; }
    .functional-evidence-row { display: grid; grid-template-columns: minmax(210px, 1fr) minmax(0, 2fr); gap: 18px; padding: 14px 18px; background: var(--panel); border-top: 1px solid var(--line); }
    .functional-evidence-row:first-child { border-top: 0; }
    .functional-evidence-row small { display: block; color: var(--muted); margin-top: 5px; }
    .functional-evidence-row p { color: var(--muted); margin: 5px 0 0; }
    .functional-evidence-row.failed > div:last-child > strong { color: var(--bad); }
    .overview-count-details { color: var(--muted); margin: 25px 0; }
    .overview-count-details summary { cursor: pointer; }
    .muted { color: var(--muted); }
    @media (max-width: 750px) {
      .overview-path { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px 16px; }
      .guided-worklist, .functional-evidence-row { grid-template-columns: minmax(0, 1fr); }
      .guided-object-detail { padding: 16px; }
      header { padding: 12px; }
      main { padding: 12px; }
    }

    .guided-search-label { display: block; font-weight: 600; margin: 10px 0 0; }
    .guided-search { width: min(100%, 520px); padding: 10px 12px; border: 1px solid var(--line); border-radius: 6px; background: var(--panel); color: var(--text); font: inherit; }

    /* One catalogue. Only the three mode switches follow a narrow viewport. */
    #status[hidden], #attention-banner:empty, .quick-actions[hidden] { display: none; }
    #status { overflow-wrap: anywhere; min-height: 0; }
    .path-help, .evidence-help { padding: 12px 0; border-bottom: 1px solid var(--line); }
    .path-help > summary, .evidence-help > summary, .review-guide > summary,
    .catalog-filters > summary, #discovery-form > summary { cursor: pointer; font-weight: 600; }
    .review-guide[open] > summary, .catalog-filters[open] > summary { margin-bottom: 10px; }
    .catalog-filters { padding: 8px 0; }
    .catalog-filters .filters { margin: 10px 0; }
    .tool-card, .guided-worklist > *, .tool-controls, .tool-group { min-width: 0; }
    .guided-object-list { max-height: 60vh; overflow-y: auto; }
    .guided-object-detail, #execute-controls, .report-detail, #discovery-form { scroll-margin-top: 68px; }
    #discovery-form[open] summary { padding-bottom: 12px; }
    #tool-search, .guided-search { min-height: 42px; }
    :focus-visible { outline: 2px solid var(--accent); outline-offset: 3px; }
    @media (max-width: 760px) {
      header { display: contents; }
      header h1 { font-size: 17px; margin: 10px 12px 2px; }
      .mode-bar {
        position: sticky; top: 0; z-index: 20; margin: 0; padding: 7px 10px;
        background: var(--bg); display: grid; grid-template-columns: auto auto minmax(0, 1fr);
        border-bottom: 1px solid var(--line); gap: 5px;
      }
      .mode-bar button { padding: 5px 8px; font-size: 13px; min-height: 40px; white-space: normal; }
      header .attention-banner, header .section-nav, header #status { margin: 6px 12px; overflow-wrap: anywhere; }
      .section-nav .view-tabs { display: flex; flex-wrap: wrap; gap: 4px; }
      .guided-object-list { max-height: 40vh; }
      .guided-object-detail, .overview-hero { padding: 14px; }
      .overview-title { font-size: 20px; }
      .tool-controls, .tool-controls input, .catalog-filters { width: 100%; }
      .guided-worklist, .tool-cards { grid-template-columns: minmax(0, 1fr); }
      .advanced-tools, .action-panel, .safe-apply-guide { overflow-wrap: anywhere; }
    }
"""
