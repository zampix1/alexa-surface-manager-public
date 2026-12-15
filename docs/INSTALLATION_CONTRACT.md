# Installation contract

These requirements apply to version `0.1.0-beta.1`.
See the [domain decision](DOMAIN_MIGRATION_DECISION.md) for upgrade context.

## 1. Required

| Requirement | Why | Failure behavior if missing |
|---|---|---|
| Home Assistant with config-entry and custom-panel support. Manual installation verified on HAOS 18.4 and Core 2026.12.2. The minimum supported version remains unknown. | Uses `async_forward_entry_setups`, config entries, HTTP views, sidebar panels. | Old HA cores fail at setup with an HA import/attribute error. Not supported. |
| **Alexa Media Player (AMP)** custom integration installed | `manifest.json` declares `alexa_media` as a dependency; the `alexapy` library arrives via AMP's requirements. | HA refuses to set up Alexa Surface Manager (dependency resolution error, config flow unavailable). No crash loop. |
| **AMP configured and logged in** (valid Alexa session) | Alexa Surface Manager has **no standalone Amazon login**. It reuses AMP's stored session cookies read-only. | Setup still succeeds (by design — see §4B). Every Alexa-touching service fails with an explicit, sanitized error telling you to re-authenticate AMP. |
| **Administrator HA account** | Adding the config entry (HA core), sidebar visibility, data and action endpoints require an administrator. The iframe loads static HTML without authentication. User service calls require an active administrator. HA internal calls with a context and no user ID remain possible. Review a dry run before applying changes. | Non-admin panel/API requests are rejected with 401 (`test_panel_admin_gate`). |

## 2. Installation

The manifest declares `alexa` and `matter` as optional integrations
through `after_dependencies`. A configured Alexa Smart Home connection
is used for targeted adoption. A registered Matter light is required for
verified control. Neither is required to read inventory through AMP.

1. Install and log in **Alexa Media Player** first; verify it works.
2. Choose the [Marketplace](#marketplace) or copy `custom_components/alexa_surface_manager/` from the release ZIP into `<config>/custom_components/`.
3. Restart Home Assistant.
4. Settings → Devices & Services → Add integration → **Alexa Surface Manager**.
   All fields are optional:
   - `account`: leave empty for the supported single-account setup (see §5).
   - `output_dir`: report directory, default `alexa_surface_manager` (under `<config>`).
   - `room_name_map`: JSON object; invalid JSON is rejected in the form with
     no entry created (`config_flow.py`).
5. Done. Setup registers the sidebar panel, HTTP views, 60 services and two
   diagnostic entity platforms. It performs **no Alexa call, no login, no
   mutation and creates no files or directories** (`test_r1b_install_lifecycle`).

Only one config entry is allowed (single-instance guard, `test_s4b3b_import_flow`).

An enabled config entry takes precedence over an explicit legacy
`alexa_surface_manager:` declaration in `configuration.yaml`. A single set of
platforms stays active. YAML can resume after the last enabled entry is
removed or disabled. Loading the component without a YAML declaration does
not create a fallback configuration.

### Marketplace

On Core 2026.11 and later, use the [built-in successor to HACS](https://www.hacs.xyz/docs/marketplace/).
Back up Home Assistant first. The Marketplace and the manual installer
write to the same directory. Use one method for future updates.

1. Select **Settings → Marketplace → Add from link**. Connect GitHub using
   the [Home Assistant device flow](https://www.home-assistant.io/integrations/marketplace/#connecting-github).
   Paste `https://github.com/zampix1/alexa-surface-manager-public`.
   The detected category should be **Integration**.
2. Select **Alexa Surface Manager**. Include prereleases and check the
   proposed version. If needed, use **Menu → Install another version**.
   For this beta the expected tag is `0.1.0-beta.1`. A short commit ID
   means the default branch is being offered. Confirm only the desired ref.
3. After installation, restart when requested. Add the configuration entry
   only if it does not exist. Keep **Pre-releases included** enabled for
   beta notifications. Open **Settings → Updates** or the repository page
   to update. The update dialog shows the current and target versions.
4. Restart when prompted. Refresh the repository information, check that
   both versions match, and open the ASM panel. A successful download can
   precede the restart that loads that code. Restore your backup if needed.

The [lab record](MATRICE_SERVIZI_14A_IT.md#fase-18a) covers a repository
revision installed into an empty component directory, an update to the
first published prerelease and preservation of an existing ASM entry.
The Marketplace extracts the component directory from the source archive.
The original beta tag therefore includes synthetic tests absent from the
manual ZIP. The corrected layout keeps tests outside the installed tree.
The fix takes effect for builds from that revision onward. The published
tag remains unchanged.

## 3. Optional

| Item | Role when present | When absent |
|---|---|---|
| `alexa.yaml` | Audited/edited by the YAML exposure workflow (AASKA/HAASKA-style Smart Home config). | Setup unaffected. YAML services fail with an explicit "Alexa YAML `<path>` does not exist" error. **Never created automatically.** The full analysis marks these steps `OPTIONAL_UNAVAILABLE` and still builds summaries. Invalid files are errors. Only explicit skill workflows need the file. |
| HAASKA / AASKA skill | Its endpoints appear under the `Home Assistant` manufacturer filter in reports. | Nothing blocks; unrelated functionality unaffected (no code dependency). |
| `<output_dir>/ignore.yaml` | Ignore policy consumed by audits. | Loaders report `exists: false`; created only by an explicit, confirmed `apply_policy` run. |
| `<output_dir>/semantic_devices.yaml` | Semantic device policy. | Same as above (`apply_semantic_policy`). |
| Native-bridge / report workflows | Dry-run planning tools. | Purely opt-in services. |

## 4. Expected failure behavior and recovery

**A. AMP not installed.** HA cannot resolve the `alexa_media` dependency: the
integration does not load and the config flow cannot start. No crash loop, no
half-registered panel. *Recovery:* install and configure AMP, restart HA.

**B. AMP installed but session unavailable/expired.** Setup intentionally
succeeds so the integration can recover without a reinstall. At service time
the client fails closed:

- No session cookies at all → `Alexa session unavailable: no Alexa Media
  Player session cookies were found. Re-authenticate Alexa Media Player and
  retry.` (`test_s4a4`)
- Expired/unauthorized session (HTTP 401/403 or GraphQL auth errors) →
  `Alexa session expired or unauthorized during <operation>… Re-authenticate
  Alexa Media Player and retry.` Messages carry only the operation, HTTP
  status and a boolean — never tokens, cookies or response bodies (`test_s4a4`).
- No mutation is attempted on a failed session (`test_s4a4`,
  `test_s4a3_mutation_inventory_preconditions`).

The session state is visible via the `check_alexa_session` service, the
`sensor.alexa_surface_manager_session_status` sensor and the panel header.
*Recovery:* re-login in AMP, then re-run `check_alexa_session`.

**C. Selecting an AMP entry.** With `account` empty, ASM requires exactly one
AMP entry. When supplied, the selector must match a single full email
address after trimming whitespace and ignoring case. Partial matches,
blank whitespace, missing or duplicate matches and a disabled selected
entry stop the request. Check the configured account and resolve duplicates
before retrying. Multi-account use remains outside the tested scope.

**D. Invalid configuration/options.** The config and options flows validate
`room_name_map` JSON and show a field error without creating an entry or any
partial state (`test_r1b_install_lifecycle`).

**E. Report paths.** The report directory is created only on the first report
write, always under `<config>`; parent-traversal and absolute paths outside
`<config>` are rejected (`test_report_write_containment`,
`test_r1b_install_lifecycle`).

**F. Throttling / transient Alexa errors.** Read-only calls retry a bounded
number of times and raise sanitized errors; HTTP 429 is surfaced as throttling
and never retried or misread as an auth failure (`test_s4a5`).

## 5. Unsupported for this candidate

- Installation without Alexa Media Player.
- Multiple Alexa accounts. The `account` selector exists and disambiguation
  errors are tested, but multi-account operation is unproven end-to-end.
- Amazon regions/marketplaces other than the one AMP is logged into on the
  test installation. Untested regions are unsupported.
- Public exposure of the HA REST API or of the panel endpoints.
- Unattended mutations. Preview and review changes first. Check each service
  schema for its execution flags. Some actions accept only `execute`, while
  others require both `execute` and `confirm`.
- Standalone HACS on older cores, a minimum HA version and an update
  between two published prereleases remain unverified.

The semantic model looks for the shared Matter/Shelly package by default.
Supply the complete `package_paths` list to scan other wrappers as well.

## 6. Lifecycle contract

| Event | Behavior |
|---|---|
| Setup (entry or YAML) | Registers panel + 60 services once (idempotent flags); no network, no file writes (`test_r1b_install_lifecycle`). |
| Save changed options | HA reloads the entry automatically. Reports use the new directory, the area map is refreshed and prior previews expire. No manual restart is needed. |
| Reload / restart | Keep entity unique IDs stable. Reuse HTTP routes for the lifetime of the HA HTTP server. Do not duplicate service handlers or listeners. |
| Diagnostics | Publish valid status values and nonnegative counts per source. A valid zero remains visible. Missing inputs remain unavailable. Local paths and detailed report fields are restricted to the admin data API. Previously recorded states remain in HA history. |
| Failed platform unload | Keep the current runtime and registrations intact. |
| Last configuration removed or disabled | Detach the coordinator, 60 services and sidebar. The retained handlers refuse requests, including the static HTML. An authenticated administrator gets HTTP 404. Re-adding ASM activates the routes without a restart. |
| Explicit legacy YAML still present | Use the YAML configuration when the last enabled entry is removed or disabled. The removal hook only resumes deferred YAML. |
| Files and cloud state | Reports, policies and `alexa.yaml` survive removal. Removal makes no Alexa changes. |

The lifecycle suite exercises fallback and unload failures with synthetic
settings. The second-instance test covered entry-only disable, re-enable,
removal, re-addition and reload. See [validation notes](AI_HANDOFF.md).

### Manual cleanup after uninstall

1. Remove any legacy `alexa_surface_manager:` declaration from `configuration.yaml` and remove the integration entry in Settings → Devices & Services.
2. Delete `<config>/custom_components/alexa_surface_manager/`.
3. Optionally delete `<config>/alexa_surface_manager/` (reports + policy files). Review
   first: reports contain unmasked device/room names and stay local.
4. `alexa.yaml` belongs to your Smart Home skill setup, not to this
   integration — do not delete it unless you know you no longer need it.
5. Restart Home Assistant.

## 7. Backup expectations

- Before installing or upgrading: a standard HA backup (config directory)
  covers the integration's **local** state — it keeps none outside `<config>`.
  It does **not** undo remote Alexa discovery, endpoint/group deletion or other
  Alexa-side mutations, which a config backup cannot reverse.
- Keep both the preview and the execution report. Use the **apply report**
  containing successful reversible actions as input for `rollback_apply_report`.
  To reverse an individual queue change, prepare and review a new inverse action.
- The integration itself never touches HA backups, `.storage` (read-only
  session lookup aside) or anything outside `<config>`.
