# Alexa Surface Manager

Local Home Assistant custom integration for auditing and repairing Alexa cloud
smart-home state with the private Alexa app APIs.

> **Public name:** Alexa Surface Manager.
> **Internal Home Assistant domain:** `alexa_surface_manager`.
> The internal domain was renamed from the historical private-beta domain in
> R2-B1 (repository-wide, before any public release); it is now frozen.

The integration can work with an existing AASKA/HAASKA Smart Home skill and
`alexa.yaml`. It reuses one Alexa Media Player account. A skill is optional for
inventory and room analysis.
Component changes are tracked in `custom_components/alexa_surface_manager/CHANGELOG.md`.
See the repository README and `docs/INSTALLATION_CONTRACT.md` for setup.

The integration exposes a config flow with explicit option labels for report
output and Alexa room-name normalization.

Start with **Panoramica** and open **Risolvi** to review one issue or device.
Use **Strumenti avanzati** for the service catalog. For room corrections,
decide whether the Home Assistant area or Alexa group is authoritative.
Regenerate older repair plans before applying them. A transfer requires
verification of the destination before removing the source membership.

## Service reference

- `alexa_surface_manager.refresh_inventory`
- `alexa_surface_manager.check_alexa_session`
- `alexa_surface_manager.start_discovery`
- `alexa_surface_manager.diff_inventory`
- `alexa_surface_manager.build_post_discovery_drift`
- `alexa_surface_manager.export_report`
- `alexa_surface_manager.prune_reports`
- `alexa_surface_manager.validate_policy`
- `alexa_surface_manager.build_policy_editor`
- `alexa_surface_manager.render_policy`
- `alexa_surface_manager.build_approved_policy_plan`
- `alexa_surface_manager.apply_policy`
- `alexa_surface_manager.audit_alexa_yaml`
- `alexa_surface_manager.build_yaml_editor`
- `alexa_surface_manager.build_alexa_yaml_plan`
- `alexa_surface_manager.build_yaml_cleanup_plan`
- `alexa_surface_manager.build_semantic_yaml_plan`
- `alexa_surface_manager.build_approved_yaml_plan`
- `alexa_surface_manager.render_alexa_yaml`
- `alexa_surface_manager.apply_alexa_yaml_plan`
- `alexa_surface_manager.list_rooms`
- `alexa_surface_manager.audit_complex_devices`
- `alexa_surface_manager.validate_semantic_policy`
- `alexa_surface_manager.render_semantic_policy`
- `alexa_surface_manager.apply_semantic_policy`
- `alexa_surface_manager.build_semantic_device_model`
- `alexa_surface_manager.build_master_feature_wizard`
- `alexa_surface_manager.build_master_feature_create_plan`
- `alexa_surface_manager.control_master_light`
- `alexa_surface_manager.build_native_discovery_preview`
- `alexa_surface_manager.build_native_state_report_preview`
- `alexa_surface_manager.build_native_readiness_report`
- `alexa_surface_manager.build_native_directive_plan`
- `alexa_surface_manager.build_native_handler_fixtures`
- `alexa_surface_manager.build_native_dispatch_dry_run`
- `alexa_surface_manager.audit_alexa_to_ha`
- `alexa_surface_manager.build_room_sync_plan`
- `alexa_surface_manager.build_room_membership_editor`
- `alexa_surface_manager.build_room_assignment_editor`
- `alexa_surface_manager.build_voice_surface_report`
- `alexa_surface_manager.build_voice_ready_report`
- `alexa_surface_manager.build_attention_report`
- `alexa_surface_manager.run_voice_ready_check`
- `alexa_surface_manager.build_rename_advisor`
- `alexa_surface_manager.build_repair_plan`
- `alexa_surface_manager.apply_repair_plan`
- `alexa_surface_manager.rollback_apply_report`
- `alexa_surface_manager.build_autofix_plan`
- `alexa_surface_manager.apply_autofix_plan`
- `alexa_surface_manager.apply_ha_area_suggestions`
- `alexa_surface_manager.rename_endpoint`
- `alexa_surface_manager.rename_group`
- `alexa_surface_manager.add_endpoint_to_group`
- `alexa_surface_manager.remove_endpoint_from_group`
- `alexa_surface_manager.delete_endpoint`
- `alexa_surface_manager.delete_group`
- `alexa_surface_manager.sync_rooms_from_ha_areas`
- `alexa_surface_manager.suggest_ha_areas_from_alexa`

Diagnostic entities:

- `sensor.alexa_surface_manager_findings_total`
- `sensor.alexa_surface_manager_homeless_endpoints`
- `sensor.alexa_surface_manager_duplicate_endpoint_names`
- `sensor.alexa_surface_manager_last_report`
- `sensor.alexa_surface_manager_inventory_added`
- `sensor.alexa_surface_manager_inventory_removed`
- `sensor.alexa_surface_manager_inventory_changed`
- `sensor.alexa_surface_manager_session_status`
- `sensor.alexa_surface_manager_session_endpoints`
- `sensor.alexa_surface_manager_voice_critical`
- `sensor.alexa_surface_manager_voice_warnings`
- `sensor.alexa_surface_manager_voice_ready_actions`
- `sensor.alexa_surface_manager_voice_status`
- `sensor.alexa_surface_manager_post_discovery_drift`
- `sensor.alexa_surface_manager_post_discovery_needs_diff`
- `sensor.alexa_surface_manager_post_discovery_status`
- `sensor.alexa_surface_manager_attention_status`
- `sensor.alexa_surface_manager_attention_quick_actions`
- `binary_sensor.alexa_surface_manager_needs_attention`

Each diagnostic sensor uses its own report. A session check alone can publish
`ok` or `error` before the first repair plan. Missing values are unavailable,
and zero is a valid count. Needs Attention uses the available signals from the
session, repair, voice, post-discovery and attention reports. With no signal
it remains unavailable. Check the actual entity IDs assigned by Home Assistant.

Users with entity access can see aggregate counts and status. Detailed report
attributes and local paths stay out of entity states. Older recorder history
may still contain attributes saved by previous versions.

Saving options reloads the active entry. Review queued actions again after
changing the report directory or room map. Removing the last active configuration
detaches the sidebar and services and disables HTTP handlers immediately.
Explicit legacy YAML can keep the integration active. Reports are preserved.

HTTP diagnostics:

- `/api/alexa_surface_manager/summary`
- `/api/alexa_surface_manager/panel-data`
- `/api/alexa_surface_manager/action`
- `/api/alexa_surface_manager/panel`

Sidebar panel sections:

- Mobile layout: the header keeps only Audit, Inventory and Reload visible;
  the remaining commands are grouped under a collapsed command menu so the
  companion app does not lose the first viewport to the toolbar.
- Dashboard workflow: the first view shows compact cards for voice readiness,
  room/group cleanup, HAASKA YAML and native bridge status; detailed report
  tables stay in dedicated drill-down views and become labeled cards on mobile.
- Alexa session health: lightweight login + Smart Home endpoint query with
  report status; included in Run voice check and surfaced as a voice-ready
  critical row when the session is broken.
- Alexa to HA audit: room membership, orphan entities, external endpoints and
  empty/meta groups.
- External room policy: Echo, Fire TV, thermostats, temperature sensors and
  appliance endpoints are reported as allowed room members, while external
  lights/switches/plugs/power or color-capable endpoints remain cleanup
  candidates.
- Inventory and policy: inventory diffs, empty/duplicate rooms, duplicate
  logical devices, color/CCT endpoint policy, voice surface and rename advisor.
- Report history: latest JSON reports, including raw `inventory_*.json`
  snapshots, are visible from the panel with compact counts; inventory rows can
  launch a diff against the immediately previous snapshot, or compare any two
  selected inventory snapshots.
- Post-discovery drift: report-only check that links the latest discovery report
  with the latest inventory diff and warns when a post-discovery drift check is
  missing or found changes.
- Voice ready: aggregates the latest inventory drift, audit, YAML, policy,
  semantic and voice command reports into critical/warning status plus ready
  cleanup actions; the overview can run the full refresh directly.
- Next actions: converts the voice-ready aggregate into a prioritized
  report-only action list with P0/P1/P2 rows and suggested next dry-run service.
  The voice-ready overview shows the first runnable quick actions as compact
  buttons, skipping suggestions that require manual row selection.
- Run voice ready check: one report-only command refreshes inventory, inventory
  diff, Alexa-to-HA audit, room assignment editor, YAML plan, YAML editor,
  YAML cleanup plan, policy, policy editor, semantic, master wizard, homeless
  triage, native Discovery preview, native state report preview, native
  readiness, native directive plan, native handler fixtures, native dispatch
  dry-run, rename advisor and voice-command reports before rebuilding the
  aggregate and next actions status.
- Semantic device model: extracts HA master-wrapper relationships such as
  Shelly power relay plus Matter/Tuya/SP511E feature light, then validates
  Alexa exposure rules without writing files.
- Master/feature wizard: turns the semantic model into a per-device checklist
  for master HA light, Shelly power relay, feature light, YAML exposure,
  Alexa room membership and next review actions; the same checklist is visible
  as `Master wizard` rows in the inventory/policy panel.
- Master/feature create plan: builds a report-only creation plan for a new
  master light from `master_entity`, Shelly `power_entity` and smart
  `feature_entity`, including package YAML, `alexa.yaml`, semantic policy
  snippets and review actions. YAML include/config/exclude actions can be
  dry-run from the action queue; package and semantic policy snippets remain
  manual review. Opt-in `verified_matter` selects the guarded runtime controller
  for a registered Matter feature light; legacy generation remains the default.
- Verified composed-light control: `control_master_light` requires an exact
  semantic-policy binding plus execute/confirm. It uses fresh device reads after
  supply restoration and corrects stale color feedback through the normal HA
  Matter model. Pair commands are serialized; no blind actuator retries or
  additional panel buttons. Client compatibility is checked before actuation.
- Native discovery preview: builds a report-only Alexa Smart Home
  `Discover.Response` candidate from `alexa.yaml` and current HA state,
  including endpoint ids, friendly names, display categories and estimated
  Alexa capabilities. This is the first bridge-native artifact and does not
  expose an endpoint or call Alexa. The payload builder lives in the pure
  `native_bridge.py` module; Home Assistant only supplies state snapshots.
- Native state report preview: translates current HA states into Alexa context
  properties such as power, brightness, color temperature, sensor detection,
  lock state, cover/fan range and endpoint health. The same pure bridge module
  performs the HA-state-to-Alexa-property conversion for tests and dry-runs.
- Native readiness report: summarizes the Discovery preview into data
  blockers, capability-mapping reviews and directive handlers required for a
  future native Smart Home backend. Handler work is tracked as ready/planned
  roadmap actions, not as a production voice warning.
- Native directive plan: turns the Discovery preview into a report-only
  implementation matrix for future native handlers, including Alexa directive
  names, handler names, state providers and Home Assistant service-call
  templates. It does not expose a backend and does not execute service calls.
- Native handler fixtures: turns the directive plan into report-only sample
  Alexa requests, expected HA service calls and response skeletons. These are
  implementation/test fixtures for the future native backend, not live
  execution.
- Native dispatch dry-run: validates handler fixtures through the planned
  dispatch shape, confirming endpoint id, cookie, HA call, response event and
  context properties without executing HA services. When a native state report
  is available, context placeholders are resolved to report values; invalid
  fixtures get report-only `Alexa.ErrorResponse` skeletons. Each row includes a
  `runtime_envelope` for the future backend dispatcher. The dry-run also checks
  required directive payload fields and basic numeric ranges, so incomplete or
  obviously invalid fixture/request payloads are rejected before any active
  backend exists. Payload-derived and selected current-state-derived HA service
  data is also resolved into a preview field in the runtime envelope while
  preserving the original template. A pure request-preview helper can also
  validate one real Alexa directive against the planned fixtures without
  exposing an endpoint.
- Semantic policy validation: checks `alexa_surface_manager/semantic_devices.yaml` before
  it is used by the semantic model, reporting malformed entries, duplicate
  masters and incomplete master/power/feature declarations.
- Semantic policy preview: renders a normalized `semantic_devices.yaml`
  candidate from the latest semantic model report without writing it.
- Semantic policy apply: writes a rendered semantic policy only through a
  dry-run-first service with diff, backup and explicit `execute` + `confirm`.
- Policy preview: renders normalized `ignore.yaml` from current policy and
  optional homeless triage suggestions without writing files.
- Policy editor data: turns current `ignore.yaml` entries and homeless-triage
  suggestions into panel rows, including matched, stale, legacy and invalid
  policy values.
- Policy apply: writes rendered `ignore.yaml` only through a dry-run-first
  service with diff, backup and explicit `execute` + `confirm`.
- Alexa YAML audit: compares `alexa.yaml` `smart_home.filter` and
  `entity_config` with HA state and Alexa cloud endpoints, report-only.
- Alexa YAML editor data: turns the YAML audit plus the latest YAML plan into
  editor rows with current metadata, Alexa endpoint count and pending YAML
  actions.
- Alexa YAML plan: turns YAML audit warnings into conservative report-only
  suggested edits before any future writer is allowed to touch the file.
- Semantic YAML plan: converts master Shelly + bulb/feature semantic findings
  into guarded YAML buckets, so safe raw-entity excludes can flow into the same
  backup/diff writer while exposure changes remain review-first.
- Alexa YAML preview: renders a normalized `smart_home.entity_config`
  candidate block from the latest YAML audit without writing files.
- Alexa YAML apply: applies only safe YAML plan actions, dry-run by default,
  with explicit confirmation and automatic backup before writing.
- Export: quick CSV/Markdown export from the latest Alexa-to-HA audit, plus
  generic `export_report` service for any JSON report by path or latest prefix.
- Report retention: `prune_reports` previews old JSON report cleanup by
  prefix, age and per-prefix keep count; deletion requires explicit
  `execute` + `confirm` and is dry-run only from the panel.
- Discovery: guarded `start_discovery` service for explicit AASKA skill ids;
  it is report-only unless `execute` and `confirm` are both true.
- Room sync: HA area to Alexa room dry-run plus Alexa room to HA area
  suggestions and guarded dry-run/apply for HA area updates from Alexa rooms.
- Room membership editor data: builds a room-to-endpoint matrix with
  remove-membership action payloads, ready for dry-run from the action queue.
  The same matrix is also visible as room/member insight rows for auditing
  wrong room assignments.
- Room assignment editor: builds endpoint-centric rows with current Alexa
  rooms, desired HA-derived Alexa room, homeless status, mismatch reasons and
  add/remove-room actions that can be selected from the normal action queue.
- Operational plans: repair/autofix/room-sync action buckets with dry-run
  buttons for supported safe service calls.
- Action queue: selectable plan actions with JSON preview, queue dry-run and
  explicit `EXECUTE` confirmation for reversible rename/add/remove membership
  actions only. Delete and bulk apply services stay dry-run from the panel.
- Write reports: executed write services attach an `inventory_change` diff when
  the before/after Alexa inventory fetch succeeds.
- Complex-device wizard data: duplicate HA/external light endpoints include
  external room memberships and room-specific remove-from-group actions.
- Semantic exposure rules: for Shelly-powered smart lamps, expose the HA master
  light, keep raw power/feature entities out of Alexa rooms, and exclude raw
  entities in `alexa.yaml` so future discovery/domain exposure cannot readd
  them as primary voice targets.
- Semantic policy: `alexa_surface_manager/semantic_devices.yaml` can declare explicit
  master light, power entities, feature entities and supported Alexa features
  when the relationship cannot be inferred from template packages.
- Semantic YAML apply path: `build_semantic_yaml_plan` reports can be passed to
  `apply_alexa_yaml_plan.report_path`; the writer skips unsafe conflicts such as
  adding an exclude while the same entity is still explicitly included.
- Targeted YAML dry-run: YAML plan rows can be selected in the action queue; the
  panel wraps selected `yaml_*` actions into `apply_alexa_yaml_plan` with
  `actions: [...]`, so review items can be inspected one by one before any
  explicit service-level execute.
- Missing HA entity cleanup: `build_alexa_yaml_plan` turns stale
  `alexa.yaml` entries into review-only `yaml_remove_entity_config` and
  `yaml_remove_include_entity` actions, so removed sensors can be cleaned with
  the same dry-run/approval writer.
- YAML cleanup plan: `build_yaml_cleanup_plan` promotes only missing-HA-entity
  cleanup actions into a dedicated plan that can be dry-run or explicitly
  applied with the guarded YAML writer. High-value voice domains such as
  `cover`, `light`, `switch`, `climate`, `fan` and `lock` stay in review.
- Approved YAML plan: selected YAML actions from one source report can be
  persisted as a new `build_approved_yaml_plan` report with the selected actions
  promoted to `safe_actions`, ready for the normal dry-run/apply writer.
  `apply_alexa_yaml_plan` uses the newest approved YAML plan by default when no
  explicit report path is supplied.
- Approved policy plan: selected `build_policy_editor.suggested_entries` can be
  rendered into a `build_approved_policy_plan` report. `apply_policy` can then
  dry-run or explicitly write that report to `alexa_surface_manager/ignore.yaml`.
- Policy approval preview: the action queue has a dedicated approve button for
  selected policy entries, with source report, stale-row checks and per-entry
  `ignore.yaml` effect details.
- Approval preview: the action queue shows a compact approval check for YAML
  selections, including source report, bucket mix, stale rows and non-YAML rows,
  before enabling the approved-plan write.
- Approval detail: YAML approvals include a per-action table with bucket,
  service, entity, reason and expected `alexa.yaml` effect.

Options:

- `output_dir`: report directory below `/config`
- `room_name_map`: HA area name to Alexa room name map, useful when names differ
  (`Camera da letto` -> `Camera`, `Corridoio` -> `Disimpegno`, etc.)
- `alexa_surface_manager/ignore.yaml`: optional policy file for intentionally homeless
  endpoints and external room membership overrides. Supported external override
  keys are `allowed_external_room_*` and `review_external_room_*` for `names`,
  `manufacturers`, `categories` and `capabilities`.

Review the preview before executing a change. Reports are written under
`/config/alexa_surface_manager` by default. Keep them private. The internal
light controller reports its outcome via an event.

This integration reuses the existing Alexa Media Player session from
`.storage/core.config_entries`; it does not implement a standalone Amazon login.
